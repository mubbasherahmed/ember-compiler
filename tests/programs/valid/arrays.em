// Arrays: literals, repeat literals, len(), indexing, pass-by-reference.
fn sum(a: [int; 5]) -> int {
    let s = 0;
    for i in 0..len(a) {
        s += a[i];
    }
    return s;
}

fn bubble_sort(a: [int; 8]) {
    for i in 0..len(a) {
        for j in 0..len(a) - 1 - i {
            if a[j] > a[j + 1] {
                let t = a[j];
                a[j] = a[j + 1];
                a[j + 1] = t;
            }
        }
    }
}

fn show(a: [int; 8]) {
    print(a[0], a[1], a[2], a[3], a[4], a[5], a[6], a[7]);
}

fn main() {
    let a = [3, 1, 4, 1, 5];
    print(sum(a), len(a));

    let zeros: [int; 4];
    print(zeros[0], zeros[3]);

    let sevens = [7; 3];
    print(sevens[0] + sevens[1] + sevens[2]);

    let flags = [false; 4];
    flags[2] = true;
    print(flags[1], flags[2]);

    let v = [42, -7, 19, 0, 88, 3, 3, -20];
    bubble_sort(v);          // arrays are passed by reference
    show(v);

    let words = ["alpha", "beta", "gamma"];
    words[1] = "BETA";
    print(words[0], words[1], words[2]);

    let squares: [int; 10];
    for i in 0..10 { squares[i] = i * i; }
    squares[9] += 1;
    print(squares[3], squares[9]);
}
