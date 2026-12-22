// Sieve of Eratosthenes: count and list primes below 100.
fn main() {
    let composite = [false; 100];
    let count = 0;
    for n in 2..100 {
        if composite[n] { continue; }
        count += 1;
        let m = n * n;
        while m < 100 {
            composite[m] = true;
            m += n;
        }
    }
    print("primes below 100:", count);
    for n in 90..100 {
        if !composite[n] { print("largest:", n); }
    }
}
