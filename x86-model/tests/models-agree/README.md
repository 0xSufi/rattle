# models-agree

The model exists twice, in Lean (`x86/lean`) and in AnTT (`x86/antt`). This test runs both on the same instructions and compares what they compute.

```
export ANTT_HOME=/path/to/antt-checkout
tests/models-agree/run.sh            # ends with MODELS AGREE: 1121 samples (1121 decodings, 1110 executions)
tests/models-agree/run.sh selftest   # then also checks that the comparison can fail
```

It needs what `build_all.sh` needs (`lake`, and `antt` through `env.sh`) and `python3`. With the Lean model built, a run takes about a minute on 32 cores and 11 minutes of processor time, most of it AnTT checking the model again for each module of samples. `JOBS` sets how many AnTT evaluations run at a time (default: all cores), and `CHUNK` how many samples share a module (default: 40).

## What is compared

`samples.txt` lists 1121 samples: the bytes of an instruction with the registers, flags and memory to run it from. `gen.py` writes the list from tables and a fixed seed, and `run.sh` stops if the two differ.

| Class | Samples | What they hold |
|---|---|---|
| `mov`, `extend`, `lea`, `xchg` | 67 | MOV, MOVZX, MOVSX, MOVSXD, the sign extensions of the accumulator, LEA and XCHG at 8, 16, 32 and 64 bits, between registers, memory and immediates |
| `alu`, `test`, `unary` | 117 | ADD, ADC, SUB, SBB, CMP, AND, OR, XOR, TEST, INC, DEC, NEG, NOT |
| `shift` | 61 | shifts, rotates and double shifts, by 1, by an immediate, by CL and by 0 |
| `mul`, `div` | 50 | MUL, the three forms of IMUL, DIV and IDIV, with division by zero and quotients that do not fit |
| `xadd`, `cmpxchg` | 23 | XADD, CMPXCHG, CMPXCHG8B and CMPXCHG16B, equal and unequal, with and without LOCK |
| `cmov`, `setcc`, `jcc` | 121 | every condition, taken and not taken, with JRCXZ and LOOP |
| `stack`, `branch` | 48 | PUSH, POP, PUSHF, POPF, ENTER, LEAVE, CALL, RET and JMP, near and far, IRET, with targets that are not canonical |
| `bit`, `scan`, `bmi` | 79 | BT, BTS, BTR, BTC, BSF, BSR, POPCNT, LZCNT, TZCNT, BSWAP, MOVBE, BMI1, BMI2 and ADX |
| `string` | 49 | MOVS, STOS, LODS, CMPS and SCAS, alone and under REP, in both directions |
| `prefix` | 44 | operand size, address size, REX, segment overrides, LOCK where it is valid and where it faults, repeated prefixes, the limit of 15 bytes |
| `misc` | 53 | flag instructions, CPUID, RDRAND, system calls, privileged instructions in ring 3, I/O, software interrupts, fences, FS and GS bases |
| `mode32` | 54 | 32-bit code in long mode, with the opcodes that 64-bit mode lacks |
| `sse`, `avx` | 101 | moves, integer and floating-point arithmetic, shuffles, comparisons, AES and FMA, at 128 and 256 bits, aligned and not |
| `undefined` | 88 | instructions with flags or results that the manuals leave undefined, on Intel and on AMD, as the processor leaves them and as freely as its vendor's profile admits |
| `fault` | 13 | page faults of loads, stores, the stack and code, and of an operand that crosses into an unmapped page |
| `invalid` | 153 | undefined and reserved opcodes, x87 and MMX, opcodes of other vendors and of extensions that the processor lacks or the model omits, and 11 encodings that end early |

For each sample the two sides print two values, which `compare.py` reads into one form and compares field by field:

- **The decoding.** How `decode` ends on the bytes (an instruction, invalid, too long, not modelled, or more bytes needed) with the number of bytes left over, each choice that the decoder leaves to the processor, and the bytes that `encode` gives back for the instruction. Instructions are compared as constructor trees, since the two copies name the same constructors.
- **One instruction cycle**, for all but the 11 samples that end early. Both sides run `x86Isa` on the sample's registers and answer its requests with the same small function over a flat memory. The result is how the cycle ends (the next instruction, an exception with its error code, an instruction that is not modelled), the 16 general registers, RIP, RFLAGS, the bases of FS and GS, the 16 vector registers and MXCSR, the bytes at the addresses that were written, and the trace of every request with its answer: each translation, fetch, load, store, locked update and fence, in order. A fault ends with the registers that it restores.

Where the manuals leave flags or results undefined, the model asks which of the allowed behaviors happens (`Req.choice`) and, if the result is free, for the value (`Req.any`), or else takes it from the processor's `CpuModel.result`. These requests and their answers are part of the trace, so the comparison covers how each model represents the undefined parts, not a masked value.

`known-differences.txt` is for differences that are findings: a sample listed there must differ in exactly the way written down, and any other difference fails. It is empty.

## What is not compared

- The machine of `Exec/Interp`: page tables, the TLB, store buffers, several processors, interrupts between instructions, and virtual machines. The samples run on one logical processor in ring 3 of long mode, with every page but one mapped to itself.
- Requests that the harness leaves unanswered. RDTSC and RDTSCP ask the platform for the time, so the comparison of these two samples ends at that request.
- Registers outside the list above: x87, mask registers, segments other than the bases of FS and GS, control registers and MSRs.
- Real processors. Both sides are the model. `x86/docs/CLAIM.md` says how the model is tested against hardware.
- The proofs. Agreement on samples says nothing about a theorem of either side.

AnTT's side is the normal form of the same definitions, by `antt nf`, with no cache. One extension of AnTT's kernel is on, as in the model's own project file: native arithmetic on natural numbers.

## Files

| File | Contents |
|---|---|
| `gen.py`, `samples.txt` | the generator and its list |
| `Driver.lean` | Lean's side: prints `D NAME VALUE` and `E NAME VALUE` for each sample |
| `antt/ModelsAgree/Harness.antt` | AnTT's side: the same definitions as `Driver.lean` |
| `mkantt.py`, `lines.py` | write the samples as AnTT modules, and cut the normal forms into the same lines |
| `compare.py`, `known-differences.txt` | the comparison |
| `perturb.py` | changes one result, for the self-test |
