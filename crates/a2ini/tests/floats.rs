//! `floats`: the lists of numbers a key holds (colours, vectors), brackets and bad tokens.
use a2ini::floats;

const DEF: [f32; 3] = [0.05, 0.06, 0.07];

#[test]
fn plain_lists() {
    assert_eq!(floats("0.1, 0.2, 0.3", DEF).values, [0.1, 0.2, 0.3]);
    assert_eq!(floats("0.1 0.2\t0.3", DEF).values, [0.1, 0.2, 0.3]);
    assert_eq!(floats("1,2,3", DEF).read, 3);
}

#[test]
fn brackets_around_a_list() {
    // issue 169: `[0.0, 0.0, 0.0]` was red and blue at their defaults
    for s in ["[0.0, 0.0, 0.0]", "(0.0, 0.0, 0.0)", " [ 0.0, 0.0, 0.0 ] ", "[0.0 0.0 0.0]"] {
        let f = floats(s, DEF);
        assert_eq!(f.values, [0.0, 0.0, 0.0], "{s}");
        assert!(f.bad.is_empty(), "{s}: {:?}", f.bad);
    }
}

#[test]
fn a_bad_token_keeps_its_default_and_is_reported() {
    let f = floats("0.1, oops, 0.3", DEF);
    assert_eq!(f.values, [0.1, 0.06, 0.3]);
    assert_eq!(f.bad, vec![(1, "oops")]);
    assert_eq!(f.read, 2);
}

#[test]
fn short_and_long_lists() {
    let f = floats("0.5", DEF);
    assert_eq!(f.values, [0.5, 0.06, 0.07]);
    assert_eq!(f.read, 1);
    let f = floats("1, 2, 3, 4, 5", DEF);
    assert_eq!(f.values, [1.0, 2.0, 3.0]);
    assert_eq!(f.extra, 2);
}

#[test]
fn c_suffix_and_empty() {
    assert_eq!(floats("0.5f, 1F, 2", DEF).values, [0.5, 1.0, 2.0]);
    let f = floats("", DEF);
    assert_eq!(f.values, DEF);
    assert_eq!(f.read, 0);
    assert!(f.bad.is_empty());
    assert_eq!(floats("[]", DEF).values, DEF);
}
