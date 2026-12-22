// 300x300 integer matrix multiplication with flattened arrays.
fn fill(m: [int; 90000], seed: int) {
    let x = seed;
    for i in 0..len(m) {
        x = (x * 1103515245 + 12345) % 2147483648;
        m[i] = x % 100;
    }
}

fn multiply(a: [int; 90000], b: [int; 90000], c: [int; 90000]) {
    let n = 300;
    for i in 0..n {
        for j in 0..n {
            let s = 0;
            for k in 0..n {
                s += a[i * n + k] * b[k * n + j];
            }
            c[i * n + j] = s;
        }
    }
}

fn main() {
    let a: [int; 90000];
    let b: [int; 90000];
    let c: [int; 90000];
    fill(a, 1);
    fill(b, 2);
    multiply(a, b, c);
    let checksum = 0;
    for i in 0..len(c) {
        checksum = (checksum * 31 + c[i]) % 1000000007;
    }
    print(checksum);
}
