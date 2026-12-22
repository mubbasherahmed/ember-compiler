// Sieve of Eratosthenes up to 10,000,000: array and loop heavy.
fn main() {
    let composite = [false; 10000000];
    let count = 0;
    for n in 2..len(composite) {
        if composite[n] { continue; }
        count += 1;
        let m = n * n;
        while m < len(composite) {
            composite[m] = true;
            m += n;
        }
    }
    print(count);
}
