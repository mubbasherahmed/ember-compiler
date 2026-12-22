// Prime numbers below 50 with a sieve.
fn main() {
    let composite = [false; 50];
    for n in 2..len(composite) {
        if composite[n] { continue; }
        print(n);
        let m = n * n;
        while m < len(composite) {
            composite[m] = true;
            m += n;
        }
    }
}
