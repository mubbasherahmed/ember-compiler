// Count primes below 1,000,000 by trial division: tight loops with % and calls.
fn is_prime(n: int) -> bool {
    if n < 2 { return false; }
    let d = 2;
    while d * d <= n {
        if n % d == 0 { return false; }
        d += 1;
    }
    return true;
}

fn main() {
    let count = 0;
    for n in 0..1000000 {
        if is_prime(n) { count += 1; }
    }
    print(count);
}
