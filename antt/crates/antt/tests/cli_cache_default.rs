// SPDX-License-Identifier: Apache-2.0

//! A run that gives a verdict uses a cache only where `ANTT_CACHE_DIR` names one. With that
//! variable unset it reads and writes nothing under the home folder, whatever `HOME` and
//! `XDG_CACHE_HOME` hold: a cache is trusted, so a folder that an earlier run, another build or
//! another program left there must not decide a verdict that nobody asked it to.
//!
//! Each test checks a right text and a wrong one, so that "no cache" is shown both where the
//! answer is yes and where it is no.

mod common;

use std::path::{Path, PathBuf};
use std::process::{Command, Output};

const GOOD: &str =
    "pub data ℕ : Type 0 where\n  zero : ℕ\n  suc : ℕ → ℕ\n\npub one : ℕ\none = suc zero\n";
/// `zero` is no function, so the kernel never sees `bad`.
const BAD: &str = "from scratch.Good use ℕ, zero\n\nbad : ℕ\nbad = zero zero\n";
const FINE: &str = "from scratch.Good use ℕ, one, suc\n\ntwo : ℕ\ntwo = suc one\n";

struct Rig {
    root: PathBuf,
}

impl Rig {
    /// A project `scratch` of `Good` and `second`, beside a home folder and an XDG folder of its own.
    fn new(tag: &str, second: (&str, &str)) -> Rig {
        let root = option_env!("CARGO_TARGET_TMPDIR")
            .map_or_else(std::env::temp_dir, PathBuf::from)
            .join(format!("antt-cache-default-{tag}-{}", common::unique()));
        std::fs::create_dir_all(root.join("project")).expect("mkdir");
        std::fs::create_dir_all(root.join("home")).expect("mkdir");
        std::fs::create_dir_all(root.join("xdg")).expect("mkdir");
        common::scratch_project(&root.join("project"));
        common::write(root.join("project/Good.antt"), GOOD).expect("written");
        common::write(root.join(format!("project/{}.antt", second.0)), second.1).expect("written");
        Rig { root }
    }

    /// `antt ARGS .` in the project, with `cache` as `ANTT_CACHE_DIR`, or with none.
    fn antt(&self, args: &[&str], cache: Option<&Path>) -> Output {
        let mut command = Command::new(common::antt_program());
        command
            .args(args)
            .arg(".")
            .current_dir(self.root.join("project"))
            .env("HOME", self.root.join("home"))
            .env("XDG_CACHE_HOME", self.root.join("xdg"))
            .env_remove("ANTT_CACHE_DIR");
        if let Some(cache) = cache {
            command.env("ANTT_CACHE_DIR", cache);
        }
        command.output().expect("antt runs")
    }

    /// The two folders that a run with no named cache once used.
    fn standing(&self) -> [PathBuf; 2] {
        [
            self.root.join("home/.cache/antt"),
            self.root.join("xdg/antt"),
        ]
    }
}

impl Drop for Rig {
    fn drop(&mut self) {
        let _ = std::fs::remove_dir_all(&self.root);
    }
}

fn said(out: &Output) -> String {
    format!(
        "{}{}",
        String::from_utf8_lossy(&out.stdout),
        String::from_utf8_lossy(&out.stderr)
    )
}

/// Every file below `dir`, with its bytes.
fn files(dir: &Path) -> Vec<(PathBuf, Vec<u8>)> {
    let mut found = Vec::new();
    let mut left = vec![dir.to_path_buf()];
    while let Some(next) = left.pop() {
        let Ok(entries) = std::fs::read_dir(&next) else {
            continue;
        };
        for entry in entries.flatten() {
            let path = entry.path();
            if path.is_dir() {
                left.push(path);
            } else {
                found.push((path.clone(), std::fs::read(&path).expect("read")));
            }
        }
    }
    found.sort();
    found
}

/// With no cache named, two runs in a row each check everything, and neither leaves a folder
/// where the cache once stood by default.
#[test]
fn a_run_with_no_named_cache_uses_none() {
    for (second, wanted) in [(("Fine", FINE), Some(0)), (("Bad", BAD), Some(1))] {
        let rig = Rig::new("none", second);
        for run in 0..2 {
            let out = rig.antt(&["check"], None);
            let said = said(&out);
            assert_eq!(
                out.status.code(),
                wanted,
                "run {run} of {}:\n{said}",
                second.0
            );
            assert!(
                !said.contains("unchanged since it was last checked")
                    && !said.contains("from the cache"),
                "run {run} of {} took something from a cache:\n{said}",
                second.0
            );
        }
        for folder in rig.standing() {
            assert!(!folder.exists(), "{} was made", folder.display());
        }
    }
}

/// What stands in the home folder's cache is neither read nor replaced: files there with the
/// names of this project's checked modules are left byte for byte, the right text is accepted and
/// the wrong one refused.
#[test]
fn what_stands_in_the_home_folder_is_left_alone() {
    for (second, wanted) in [(("Fine", FINE), Some(0)), (("Bad", BAD), Some(1))] {
        let rig = Rig::new("planted", second);
        // What a run with a named cache writes there, as an earlier run would have left it.
        let [home, xdg] = rig.standing();
        let filled = rig.antt(&["check"], Some(&home));
        assert_eq!(filled.status.code(), wanted, "{}", said(&filled));
        assert!(!files(&home).is_empty(), "the named cache got no file");
        // Each file is then spoiled, and copied to the other folder too.
        for (path, mut bytes) in files(&home) {
            bytes.extend_from_slice(b"\nnot what antt wrote\n");
            std::fs::write(&path, &bytes).expect("written");
            let twin = xdg.join(path.strip_prefix(&home).expect("below it"));
            std::fs::create_dir_all(twin.parent().expect("a folder")).expect("mkdir");
            std::fs::write(&twin, &bytes).expect("written");
        }
        let before = (files(&home), files(&xdg));
        let out = rig.antt(&["check"], None);
        let said = said(&out);
        assert_eq!(out.status.code(), wanted, "{}:\n{said}", second.0);
        assert!(!said.contains("from the cache"), "{said}");
        assert_eq!(before, (files(&home), files(&xdg)), "a file there changed");
    }
}

/// A named cache is used as before: the second run takes the unchanged modules from it.
#[test]
fn a_named_cache_is_used() {
    let rig = Rig::new("named", ("Fine", FINE));
    let cache = rig.root.join("cache");
    let first = rig.antt(&["check"], Some(&cache));
    assert_eq!(first.status.code(), Some(0), "{}", said(&first));
    assert!(!said(&first).contains("unchanged since it was last checked"));
    let second = rig.antt(&["check"], Some(&cache));
    let told = said(&second);
    assert_eq!(second.status.code(), Some(0), "{told}");
    assert!(
        told.contains("unchanged since it was last checked"),
        "the second run with a named cache took nothing from it:\n{told}"
    );
    for folder in rig.standing() {
        assert!(!folder.exists(), "{} was made", folder.display());
    }
}

/// A variable that is set and names no folder turns no cache on, and the run says so.
#[test]
fn an_empty_or_relative_variable_names_no_cache() {
    for unusable in ["", "some/folder"] {
        let rig = Rig::new("unusable", ("Fine", FINE));
        let out = rig.antt(&["check"], Some(Path::new(unusable)));
        let said = said(&out);
        assert_eq!(out.status.code(), Some(0), "{said}");
        assert!(said.contains("the cache is off"), "{unusable:?}:\n{said}");
        for folder in rig.standing() {
            assert!(!folder.exists(), "{} was made", folder.display());
        }
        assert!(!rig.root.join("project/some").exists());
    }
}

/// `report` goes by the same rule as `check`: with no cache named, nothing is reused.
#[test]
fn a_report_with_no_named_cache_reuses_nothing() {
    let rig = Rig::new("report", ("Fine", FINE));
    for run in 0..2 {
        let out = rig.antt(&["report"], None);
        let text = String::from_utf8_lossy(&out.stdout).into_owned();
        assert_eq!(out.status.code(), Some(0), "run {run}:\n{}", said(&out));
        assert!(
            !text.contains("\"reused\": true") && !text.contains("\"reused\":true"),
            "{text}"
        );
    }
    for folder in rig.standing() {
        assert!(!folder.exists(), "{} was made", folder.display());
    }
}
