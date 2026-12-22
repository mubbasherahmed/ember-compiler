// Longest Collatz chain below 1,000,000: integer arithmetic and branches.
fn main() {
    let best = 0;
    let best_n = 0;
    for start in 1..1000000 {
        let n = start;
        let steps = 0;
        while n != 1 {
            if n % 2 == 0 { n = n / 2; } else { n = 3 * n + 1; }
            steps += 1;
        }
        if steps > best {
            best = steps;
            best_n = start;
        }
    }
    print(best_n, best);
}
