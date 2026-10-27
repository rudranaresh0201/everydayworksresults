//! The platform-free half of observe.rs, for Windows: the spec fingerprint,
//! the hash-join diff and `diffbench`. Same code as observe.rs (Linux), so the
//! two OSes fingerprint and diff identically.

use std::collections::HashMap;
use std::io::BufRead;
use std::time::Instant;

use crate::model::Node;

pub fn arg(name: &str) -> Option<String> {
    let a: Vec<String> = std::env::args().collect();
    a.iter().position(|x| x == name).and_then(|i| a.get(i + 1).cloned())
}

/// The spec's fingerprint ("Node fingerprint — stable identity across snapshots"):
///   automation_id:          role|name|automation_id
///   name, no id:            role|name|@parent_fp/child_index
///   neither:                role|@parent_fp/child_index
/// `role` is our normalised role; where that is "other" the raw UIA role is used.
pub fn fingerprints(nodes: &[Node]) -> Vec<String> {
    let mut fps: Vec<String> = Vec::with_capacity(nodes.len());
    let mut next_child: HashMap<usize, usize> = HashMap::new();
    for n in nodes {
        let ci = n.parent_idx.map(|p| {
            let c = next_child.entry(p).or_insert(0);
            *c += 1;
            *c - 1
        });
        let role = if n.role_norm == "other" { n.role.as_str() } else { n.role_norm };
        let parent = match (n.parent_idx, ci) {
            (Some(p), Some(i)) => format!("@{}/{}", fps[p], i),
            _ => "@root".to_string(),
        };
        let fp = match (&n.automation_id, n.name.is_empty()) {
            (Some(id), _) => format!("{role}|{}|{id}", n.name),
            (None, false) => format!("{role}|{}|{parent}", n.name),
            (None, true) => format!("{role}|{parent}"),
        };
        fps.push(fp);
    }
    fps
}

/// One node as the diff sees it: the four compared fields; bounds are NOT here.
#[derive(PartialEq)]
pub struct Cmp<'a> {
    name: &'a serde_json::Value,
    value: &'a serde_json::Value,
    states: &'a serde_json::Value,
    actions: &'a serde_json::Value,
}

/// The spec's O(n) hash-join diff. Fingerprint collisions are paired by order of
/// appearance (the k-th node with fingerprint F before <-> the k-th after).
pub fn diff(before: &[serde_json::Value], after: &[serde_json::Value]) -> (usize, usize, usize) {
    fn map(nodes: &[serde_json::Value]) -> HashMap<(&str, usize), Cmp<'_>> {
        let mut seen: HashMap<&str, usize> = HashMap::with_capacity(nodes.len());
        let mut m = HashMap::with_capacity(nodes.len());
        for n in nodes {
            let fp = n[0].as_str().unwrap_or("");
            let k = seen.entry(fp).or_insert(0);
            m.insert((fp, *k), Cmp { name: &n[1], value: &n[2], states: &n[3], actions: &n[4] });
            *k += 1;
        }
        m
    }
    let b = map(before);
    let a = map(after);
    let (mut added, mut changed, mut removed) = (0, 0, 0);
    for (k, v) in &a {
        match b.get(k) {
            None => added += 1,
            Some(old) if old != v => changed += 1,
            _ => {}
        }
    }
    for k in b.keys() {
        if !a.contains_key(k) {
            removed += 1;
        }
    }
    (added, removed, changed)
}

fn read_snap(path: &str, which: usize) -> Vec<serde_json::Value> {
    let f = std::fs::File::open(path).expect("open snapshot file");
    let r = std::io::BufReader::new(flate2::read::GzDecoder::new(f));
    let line = r.lines().nth(which).expect("snapshot index").unwrap();
    let v: serde_json::Value = serde_json::from_str(&line).unwrap();
    v["nodes"].as_array().unwrap().clone()
}

pub fn diffbench() {
    let a = read_snap(&arg("--a").expect("--a"), arg("--ai").map(|s| s.parse().unwrap()).unwrap_or(0));
    let b = read_snap(&arg("--b").expect("--b"), arg("--bi").map(|s| s.parse().unwrap()).unwrap_or(0));
    let runs: usize = arg("--runs").map(|s| s.parse().unwrap()).unwrap_or(100);
    let mut ms = Vec::with_capacity(runs);
    let mut res = (0, 0, 0);
    for _ in 0..runs + 1 {
        // CLOCK START: diff (both hash maps built inside, as in the spec's steps 1-5)
        let t = Instant::now();
        res = std::hint::black_box(diff(std::hint::black_box(&a), std::hint::black_box(&b)));
        ms.push(t.elapsed().as_secs_f64() * 1000.0);
        // CLOCK STOP: diff
    }
    ms.remove(0); // warm-up
    let mut s = ms.clone();
    s.sort_by(|x, y| x.partial_cmp(y).unwrap());
    let q = |p: f64| s[((s.len() - 1) as f64 * p).round() as usize];
    println!(
        "{{\"nodes_a\":{},\"nodes_b\":{},\"added\":{},\"removed\":{},\"changed\":{},\"runs\":{runs},\"median_ms\":{:.4},\"p10_ms\":{:.4},\"p90_ms\":{:.4},\"min_ms\":{:.4},\"max_ms\":{:.4}}}",
        a.len(), b.len(), res.0, res.1, res.2, q(0.5), q(0.1), q(0.9), s[0], s[s.len() - 1]
    );
}
