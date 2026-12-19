-- Copyright 2026 Anthropic PBC
-- SPDX-License-Identifier: Apache-2.0
import X86

/-! What the Lean model computes for each sample of `samples.txt`: how it decodes the bytes, and
what one instruction cycle does from the sample's state. `antt/ModelsAgree/Harness.antt` is the
same text for the AnTT model, and `run.sh` compares the two outputs.
In `../../x86/lean`: `lake env lean --run ../../tests/models-agree/Driver.lean SAMPLES`. -/
open X86 X86.Decode

namespace ModelsAgree

deriving instance Repr for ChipResult, Choice, Unmodelled, Stop, Selector, ErrorIndex, ErrorCode,
  ControlFault, DebugCause, AccessKind, Privilege, Access, GuestAccessKind, GuestAccess,
  NestedFaultCause, NestedFault, PageFaultCause, Exception, Exit, StoreKind, RmwKind, BufferedFence,
  Fence

/-! ## The processor -/

/-- The features of the processor that runs the samples. -/
def features : List Feature :=
  [.fpu, .tsc, .msr, .cmpxchg8b, .cmov, .clflush, .mmx, .fxsave, .sse, .sse2, .sse3, .ssse3,
   .sse41, .sse42, .popcnt, .movbe, .aes, .pclmulqdq, .xsave, .osxsave, .avx, .f16c, .fma,
   .cmpxchg16b, .fsgsbase, .bmi1, .bmi2, .avx2, .adx, .lahf, .lzcnt, .syscall, .nx, .longMode,
   .rdtscp]

/-- The chip whose functions give the results that the manuals leave undefined. -/
def chip : Vendor → Chip
  | .intel => .sapphireRapids
  | .amd => .zen4

def cpu (v : Vendor) : CpuModel :=
  { vendor := v, cpuid := fun _ _ => ⟨0#32, 0#32, 0#32, 0#32⟩
    result := fun f n x => ((chip v).knownResult f n x).getD 0#n
    lacksMsr := fun _ => true, features := features.contains, vmx := .absent }

def profile (v : Vendor) : Profile := v.profile.seenOn (chip v)

/-! ## A sample -/

structure Sample where
  /-- 64-bit code, or else 32-bit code in long mode. -/
  wide : Bool
  vendor : Vendor
  /-- Answers `any`, modulo the bound plus one. -/
  number : Nat
  /-- Answers `choice` where the profile admits it. -/
  wish : Bool
  /-- Fills memory and the vector registers. -/
  seed : Nat
  rip : Nat
  flags : Nat
  fsBase : Nat
  gsBase : Nat
  /-- The page whose translation faults. -/
  unmapped : Nat
  /-- The page that holds user addresses: of each 8 bytes there, the last 3 are zero. -/
  pointers : Nat
  gpr : List Nat
  code : List Byte

def Sample.mode (s : Sample) : Mode := if s.wide then .long64 else .compat32

def Sample.dialect (s : Sample) : Dialect :=
  { cpu := cpu s.vendor, mode := s.mode, apxEnabled := false, allSegments := false }

/-- A byte of memory before the instruction: the code at `rip`, and elsewhere a function of the
address and the seed. -/
def Sample.byte (s : Sample) (a : PAddr) : Byte :=
  let filled := Bits.ofNat 8 ((a * 167 + a / 256 * 13 + s.seed) % 251)
  if s.rip ≤ᵇ a && a <ᵇ s.rip + s.code.length then s.code.getD (a - s.rip) 0#8
  else if a / pageBytes != s.pointers then filled
  else if a % 8 <ᵇ 5 then filled else 0#8

def Sample.memory (s : Sample) : Contents := .ofFn s.byte

def Sample.vector (s : Sample) (i : VReg) : Bits 512 :=
  Bits.ofNat 512 ((i.toNat + 1 + s.seed) * 0x9E3779B97F4A7C15F39CC0605CEDC8341082276BF3A27251
    % 2 ^ 256)

/-- Ring 3 in long mode, as an operating system sets it up for user code. -/
def Sample.registers (s : Sample) : Regs :=
  let data := Segment.flatData (.ofBits 0x2B#16) ring3
  { gpr := .ofFn fun r => Bits.ofNat 64 (s.gpr.getD r.number 0)
    vec := .ofFn s.vector, mask := .const 0#64, rip := Bits.ofNat 64 s.rip
    flags := .ofBits (Bits.ofNat 64 s.flags), systemFlags := .ofBits 0x200#64
    mxcsr := .initial, pkru := 0#32, ssp := 0#64, x87 := .initial, tiles := .initial
    cs := if s.wide then .flatCode64 (.ofBits 0x33#16) ring3 else .flatCode32 (.ofBits 0x23#16) ring3
    ss := data, ds := data, es := data
    fs := { data with base := Bits.ofNat 64 s.fsBase }
    gs := { data with base := Bits.ofNat 64 s.gsBase }
    ldtr := .empty (.null ring0), tr := ⟨.empty (.null ring0), .b32⟩
    gdtr := ⟨0x1000#64, 0x37#16⟩, idtr := ⟨0#64, 0xFFF#16⟩, cpl := ring3
    cr0 := Cr0.ofBits 0x80050033#64, cr2 := 0#64, cr3 := .ofBits 0x2000#64
    cr4 := Cr4.ofBits 0x50620#64, cr8 := 0#4
    xcr0 :=
      { x87 := true, sse := true, avx := true, bndregs := false, bndcsr := false, opmask := false
        zmmHi256 := false, hi16Zmm := false, pkru := false, tilecfg := false, tiledata := false
        apx := false }
    efer := .known 0xD01#64, debug := .initial, xss := 0#64
    xfd := 0#64, xfdErr := 0#64, pkrs := 0#32, uintr := .initial, virt := .initial
    pasid := 0#64, userMsrCtl := 0#64
    star := .ofBits 0#64, lstar := 0#64, cstar := 0#64, fmask := 0#64, kernelGsBase := 0#64
    sysenter := ⟨.null ring0, 0#64, 0#64, 0#16⟩, tscAux := 0#32, tscAdjust := 0#64
    cet := .initial, fred := .initial
    pat := 0x0007040600070406#64, hidden := .initial }

/-! ## Decoding -/

/-- Where the parser ends on the bytes. `left` bytes are not used. -/
inductive Parsed
  | instr (i : Instr) (left : Nat)
  | invalid (left : Nat)
  | tooLong (left : Nat)
  | unmodelled (left : Nat)
  /-- The parser wants more bytes. -/
  | short
  deriving Repr

/-- A choice that the parser meets: `mayReject` if `strict`, and otherwise `reserved`. -/
structure Met where
  strict : Bool
  choice : Choice
  deriving Repr

/-- Feeds the parser, going on past each choice. The choices come latest first. -/
def parse : Parser Instr → List Byte → List Met → Parsed × List Met
  | .ret i, rest, met => (.instr i rest.length, met)
  | .invalid, rest, met => (.invalid rest.length, met)
  | .tooLong, rest, met => (.tooLong rest.length, met)
  | .unmodelled, rest, met => (.unmodelled rest.length, met)
  | .mayReject d p, rest, met => parse p rest (⟨true, d⟩ :: met)
  | .reserved d p, rest, met => parse p rest (⟨false, d⟩ :: met)
  | .next _, [], met => (.short, met)
  | .next k, b :: rest, met => parse (k b) rest met

structure Decoding where
  parsed : Parsed
  met : List Met
  /-- The bytes that `encode` gives for the instruction that `decodeBytes` finds. -/
  again : Option (Option (List Nat))
  deriving Repr

def Sample.decoding (s : Sample) : Decoding :=
  let y := parse (decode s.dialect) s.code []
  { parsed := y.1, met := y.2.reverse
    again := (decodeBytes s.dialect s.code).map fun i =>
      (encode s.dialect i).map fun bytes => bytes.map Bits.toNat }

/-! ## Running -/

/-- A request and its answer. -/
inductive Item
  | any (bound answer : Nat)
  | choice (d : Choice) (answer : Bool)
  | translate (la : Nat) (acc : Access) (mapped : Bool)
  | fetch (loc : Loc) (bytes : List Nat)
  | load (loc : Loc) (value : Nat)
  | store (kind : StoreKind) (loc : Loc) (bytes : List Nat)
  | rmw (who : RmwKind) (loc : Loc) (old new : Nat)
  | fence (f : Fence)
  | persist
  | changeTlb
  deriving Repr

/-- The registers that a sample is compared on. -/
structure View where
  gpr : List Nat
  rip : Nat
  rflags : Nat
  fsBase : Nat
  gsBase : Nat
  vec : List Nat
  mxcsr : Nat
  deriving Repr

def view (r : Regs) : View :=
  { gpr := (List.range 16).map fun i => (r.gpr.get (.ofNumber i)).toNat
    rip := r.rip.toNat, rflags := r.rflags.toNat
    fsBase := r.fs.base.toNat, gsBase := r.gs.base.toNat
    vec := (List.range 16).map fun i => (r.vec.get (Bits.ofNat 5 i)).toNat
    mxcsr := r.mxcsr.toBits.toNat }

/-- How the cycle ends. -/
inductive End
  /-- The instruction completes with these registers. -/
  | next
  /-- It faults, stops or is stuck, and the registers are those last saved. -/
  | exit (x : Exit)
  /-- It asks what the test does not answer: the platform, the APIC or a guest's memory. -/
  | unanswered
  /-- It asks more than the test's 400 requests. -/
  | unfinished
  deriving Repr

structure Running where
  ending : End
  regs : View
  /-- The requests in order, each with its answer. -/
  trace : List Item
  /-- The bytes at the addresses stored to, in the order of the stores. -/
  written : List Nat
  deriving Repr

/-- Answers the requests of a tree from `m`, where every address is mapped to itself, but for the
sample's unmapped page. `saved` are the registers that a fault restores. The trace and the
addresses come latest first. -/
def drive (s : Sample) : (fuel : Nat) → Contents → Regs → List Item → Loc → Prog Regs →
    End × Regs × Contents × List Item × Loc
  | .zero, m, saved, t, w, _ => (.unfinished, saved, m, t, w)
  | .succ _, m, _, t, w, .ret r => (.next, r, m, t, w)
  | .succ _, m, saved, t, w, .exit x => (.exit x, saved, m, t, w)
  | .succ fuel, m, saved, t, w, .ask (.any bound) k =>
    let a := s.number % (bound + 1)
    drive s fuel m saved (.any bound a :: t) w (k a)
  | .succ fuel, m, saved, t, w, .ask (.choice d) k =>
    let a := (profile s.vendor d).pick s.wish
    drive s fuel m saved (.choice d a :: t) w (k a)
  | .succ fuel, m, saved, t, w, .ask (.translate la acc) k =>
    let mapped := la.toNat / pageBytes != s.unmapped
    drive s fuel m saved (.translate la.toNat acc mapped :: t) w
      (k (if mapped then .ok la.toNat else .pageFault .notPresent))
  | .succ fuel, m, saved, t, w, .ask (.fetch loc) k =>
    let bytes := loc.map m.get
    drive s fuel m saved (.fetch loc (bytes.map Bits.toNat) :: t) w (k (some bytes))
  | .succ fuel, m, saved, t, w, .ask (.load loc) k =>
    let v := m.read (8 * loc.length) loc
    drive s fuel m saved (.load loc v.toNat :: t) w (k v)
  | .succ fuel, m, saved, t, w, .ask (.store kind bytes) k =>
    drive s fuel (m.write bytes) saved
      (.store kind bytes.loc (bytes.map fun x => x.2.toNat) :: t) (bytes.loc.reverse ++ w) (k ())
  | .succ fuel, m, saved, t, w, .ask (.rmw who loc f) k =>
    let old := m.read (8 * loc.length) loc
    drive s fuel (m.write (loc.place (f old))) saved
      (.rmw who loc old.toNat (f old).toNat :: t) (loc.reverse ++ w) (k old)
  | .succ fuel, m, saved, t, w, .ask (.fence f) k =>
    drive s fuel m saved (.fence f :: t) w (k ())
  | .succ fuel, m, saved, t, w, .ask (.persist f) k =>
    drive s fuel m (f saved) (.persist :: t) w (k ())
  | .succ fuel, m, saved, t, w, .ask (.changeTlb _) k =>
    drive s fuel m saved (.changeTlb :: t) w (k ())
  | .succ _, m, saved, t, w, .ask _ _ => (.unanswered, saved, m, t, w)

/-- One instruction cycle of `x86Isa` from the sample's state. -/
def Sample.running (s : Sample) : Running :=
  let r := s.registers
  let y := drive s 400 s.memory r [] [] (x86Isa (cpu s.vendor) r .instruction)
  { ending := y.1, regs := view y.2.1, trace := y.2.2.2.1.reverse
    written := y.2.2.2.2.reverse.map fun a => (y.2.2.1.get a).toNat }

end ModelsAgree

/-! ## Reading the samples -/

open ModelsAgree

def number (word : String) : Nat :=
  if word.startsWith "0x" then
    (word.drop 2).foldl (fun n c => 16 * n + (if c.isDigit then c.toNat - 48 else c.toNat - 87)) 0
  else word.toNat!

def bytesOf (hex : String) : List Byte :=
  let digits := hex.toList
  (List.range (digits.length / 2)).map fun i =>
    Bits.ofNat 8 (number ("0x" ++ String.ofList [digits.getD (2 * i) '0', digits.getD (2 * i + 1) '0']))

/-- A line is: name, what to compare, mode, vendor, number, wish, seed, RIP, flags, the bases of FS
and GS, the unmapped page, the page of pointers, the 16 registers and the bytes. A `#` starts a comment. -/
def sampleOf (words : List String) : Option (String × String × Sample) :=
  match words with
  | [name, what, mode, vendor, n, wish, seed, rip, flags, fsBase, gsBase, unmapped, pointers, gpr,
      code] =>
    some (name, what,
      { wide := mode == "64", vendor := if vendor == "amd" then .amd else .intel
        number := number n, wish := wish == "1", seed := number seed, rip := number rip
        flags := number flags, fsBase := number fsBase, gsBase := number gsBase
        unmapped := number unmapped, pointers := number pointers
        gpr := (gpr.splitOn ",").map number, code := bytesOf code })
  | _ => none

def flat {α : Type} [Repr α] (a : α) : String := (repr a).pretty (width := 100000000)

def main (args : List String) : IO UInt32 := do
  let [path] := args | do
    IO.eprintln "usage: Driver.lean SAMPLES"
    return 2
  for line in (← IO.FS.lines path) do
    let text := (line.splitOn "#").headD ""
    let words := (text.splitOn " ").filter (· != "")
    if words.isEmpty then continue
    let some (name, what, s) := sampleOf words | do
      IO.eprintln s!"Not a sample: {line}"
      return 2
    IO.println s!"D {name} {flat s.decoding}"
    if what == "run" then IO.println s!"E {name} {flat s.running}"
    (← IO.getStdout).flush
  return 0
