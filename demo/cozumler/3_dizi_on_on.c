#include <stdio.h>
#include <stdlib.h>

int main(void) {
    int n;
    if (scanf("%d", &n) != 1 || n <= 0) return 0;

    long long *a = (long long *)malloc((size_t)n * sizeof(long long));
    if (!a) return 1;

    for (int i = 0; i < n; i++) {
        scanf("%lld", &a[i]);
    }

    long long mn = a[0], mx = a[0];
    for (int i = 1; i < n; i++) {
        if (a[i] < mn) mn = a[i];
        if (a[i] > mx) mx = a[i];
    }

    printf("%lld\n", mx - mn);
    free(a);
    return 0;
}
