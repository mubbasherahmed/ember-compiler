// Compound assignment operators on variables and array elements.
fn main() {
    let x = 10;
    x += 5;  print(x);
    x -= 3;  print(x);
    x *= 4;  print(x);
    x /= 5;  print(x);
    x %= 5;  print(x);
    let a = [1, 2, 3];
    a[0] += 10;
    a[1] *= a[2];
    a[2] -= a[0];
    print(a[0], a[1], a[2]);
}
