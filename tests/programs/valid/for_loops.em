// Range-based for loops (end is exclusive and evaluated once).
fn main() {
    let total = 0;
    for i in 0..10 {
        total += i;
    }
    print(total);

    // the end bound is evaluated once, before the loop starts
    let n = 3;
    for i in 0..n {
        n += 1;
        print("i =", i, "n =", n);
    }

    // empty range
    for i in 5..5 {
        print("never");
    }

    // break and continue
    for i in 0..100 {
        if i % 3 != 0 { continue; }
        if i > 12 { break; }
        print(i);
    }

    // nested: multiplication table corner
    for r in 1..4 {
        let row = 0;
        for c in 1..4 {
            row = row * 10 + r * c;
        }
        print(row);
    }
}
