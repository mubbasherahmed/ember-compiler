// Longest Collatz chain for starting values below 10000.
fn steps(n: int) -> int {
    let s = 0;
    while n != 1 {
        if n % 2 == 0 { n /= 2; } else { n = 3 * n + 1; }
        s += 1;
    }
    return s;
}

fn main() {
    let best = 0;
    let best_n = 0;
    for n in 1..10000 {
        let s = steps(n);
        if s > best {
            best = s;
            best_n = n;
        }
    }
    print(best_n, best);
}
