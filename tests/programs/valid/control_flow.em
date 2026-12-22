// if / else-if / else chains, while loops, break and continue.
fn classify(n: int) -> string {
    if n < 0 {
        return "negative";
    } else if n == 0 {
        return "zero";
    } else if n < 10 {
        return "small";
    } else {
        return "large";
    }
}

fn main() {
    print(classify(-5), classify(0), classify(7), classify(42));

    // sum of odd numbers below 20, skipping multiples of 5
    let i = 0;
    let sum = 0;
    while i < 20 {
        i += 1;
        if i % 2 == 0 { continue; }
        if i % 5 == 0 { continue; }
        sum += i;
    }
    print("sum", sum);

    // first power of two above 1000
    let p = 1;
    while true {
        p *= 2;
        if p > 1000 { break; }
    }
    print("power", p);

    // nested loops: break only leaves the inner loop
    let pairs = 0;
    let a = 0;
    while a < 5 {
        let b = 0;
        while b < 5 {
            if b > a { break; }
            pairs += 1;
            b += 1;
        }
        a += 1;
    }
    print("pairs", pairs);
}
