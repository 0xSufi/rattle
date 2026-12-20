// SPDX-License-Identifier: Apache-2.0

//! The texts that mutants are made of: every `.core.antt` file below the folders given, in the order of their paths.

use crate::rng::Rng;
use crate::syntax::Text;
use antt_terms::StackBudget;
use std::cell::OnceCell;
use std::path::{Path, PathBuf};

pub struct Source {
    /// as it is shown: from the folder that was given
    pub shown: String,
    pub text: String,
    /// What line 1 says, if it is a fixture's header: `Some(true)` for `-- expect: accept`.
    pub expects_yes: Option<bool>,
    /// How often the file is chosen, against the others: once for each of its declarations up to 64, so that a
    /// long text is mutated more often than a short one and still does not take all the time; and a quarter of
    /// that if line 1 says that the front end refuses the text, since few mutants of such a text reach a kernel.
    pub weight: usize,
    read: OnceCell<Text>,
}

pub struct Corpus {
    pub files: Vec<Source>,
    /// for each file, the sum of the weights up to it and of its own
    upto: Vec<usize>,
    stack: StackBudget,
}

fn walk(at: &Path, out: &mut Vec<PathBuf>) {
    if at.is_file() {
        out.push(at.to_path_buf());
        return;
    }
    let Ok(entries) = std::fs::read_dir(at) else {
        return;
    };
    let mut entries = Vec::from_iter(entries.filter_map(Result::ok).map(|it| it.path()));
    entries.sort();
    for it in entries {
        if it.is_dir() {
            walk(&it, out);
        } else if it.to_str().is_some_and(|it| it.ends_with(".core.antt")) {
            out.push(it);
        }
    }
}

impl Corpus {
    /// `Err`: a folder that holds no core text, or a file that cannot be read.
    pub fn load(roots: &[PathBuf], stack: StackBudget) -> Result<Corpus, String> {
        let mut files = Vec::new();
        for root in roots {
            let mut found = Vec::new();
            walk(root, &mut found);
            if found.is_empty() {
                return Err(format!("{} holds no .core.antt file", root.display()));
            }
            let above = match root.is_file() {
                true => root.parent().unwrap_or(root),
                false => root,
            };
            for path in found {
                let text = std::fs::read_to_string(&path)
                    .map_err(|e| format!("{}: {e}", path.display()))?;
                let below = path.strip_prefix(above).unwrap_or(&path);
                let last = above.file_name().map(Path::new).unwrap_or(above);
                // (a fixture's first line says what is expected of it, which is not true of a mutant)
                let first = text.split_inclusive('\n').next().unwrap_or("");
                let expected = first.strip_prefix("-- expect: ").map(str::trim);
                let expects_yes = expected.map(|it| it == "accept");
                let by_the_front_end = ["Parse", "UnboundName", "AmbiguousName", "MetaInKernel"];
                let front = expected.is_some_and(|it| {
                    let kind = it.split_once('[').and_then(|it| it.1.split_once(']'));
                    it == "reject" || kind.is_some_and(|it| by_the_front_end.contains(&it.0))
                });
                let text = match expects_yes {
                    Some(_) => text[first.len()..].to_string(),
                    None => text,
                };
                files.push(Source {
                    shown: last.join(below).display().to_string(),
                    expects_yes,
                    weight: match (antt_text::lexer::blocks(&text).len().clamp(1, 64), front) {
                        (blocks, true) => blocks.div_ceil(4),
                        (blocks, false) => blocks,
                    },
                    text,
                    read: OnceCell::new(),
                });
            }
        }
        let mut sum = 0;
        let upto = Vec::from_iter(files.iter().map(|it| {
            sum += it.weight;
            sum
        }));
        Ok(Corpus { files, upto, stack })
    }

    /// The file that `rng` chooses: each by its weight.
    pub fn chosen(&self, rng: &mut Rng) -> usize {
        let at = rng.below(*self.upto.last().expect("a corpus holds a file"));
        self.upto.partition_point(|it| *it <= at)
    }

    pub fn stack(&self) -> StackBudget {
        self.stack
    }

    /// File `k` as the parser reads it.
    pub fn read(&self, k: usize) -> &Text {
        let it = &self.files[k];
        it.read.get_or_init(|| Text::read(&it.text, self.stack))
    }
}
