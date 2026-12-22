// Insertion sort and binary search on an array passed by reference.
fn insertion_sort(a: [int; 10]) {
    for i in 1..len(a) {
        let key = a[i];
        let j = i - 1;
        while j >= 0 && a[j] > key {
            a[j + 1] = a[j];
            j -= 1;
        }
        a[j + 1] = key;
    }
}

fn binary_search(a: [int; 10], target: int) -> int {
    let lo = 0;
    let hi = len(a) - 1;
    while lo <= hi {
        let mid = (lo + hi) / 2;
        if a[mid] == target {
            return mid;
        } else if a[mid] < target {
            lo = mid + 1;
        } else {
            hi = mid - 1;
        }
    }
    return -1;
}

fn main() {
    let data = [29, 3, 71, 14, 8, 55, 42, 1, 90, 17];
    insertion_sort(data);
    for i in 0..len(data) {
        print(i, data[i]);
    }
    print("index of 42:", binary_search(data, 42));
    print("index of 5:", binary_search(data, 5));
}
