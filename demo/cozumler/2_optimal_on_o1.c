#include <stdio.h>

int main(void) {
    int n;
    if (scanf("%d", &n) != 1 || n <= 0) return 0;

    long long x, mn, mx;
    scanf("%lld", &x);
    mn = mx = x;

    for (int i = 1; i < n; i++) {
        scanf("%lld", &x);
        if (x < mn) mn = x;
        if (x > mx) mx = x;
    }

    printf("%lld\n", mx - mn);
    return 0;
}
