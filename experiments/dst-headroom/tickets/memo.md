## A memo sometimes keeps an outdated value

We have memos that build on each other, roughly like this:

```cs
var f = new MemoFactory();
var rate = f.CreateSignal(1);
var discount = f.CreateSignal(0);

var price = f.CreateMemoizR(async () => await rate.Get());
var total = f.CreateMemoizR(async () => await price.Get());
var page = f.CreateMemoizR(async () => await total.Get());

var offer = f.CreateMemoizR(async () => await price.Get() * 10 + await discount.Get());
```

One task sets `rate` while other tasks read some of the memos. Rarely, and more often under load, a memo is still outdated after all of these tasks have finished:

- `page.Get()` returns the value from before the `Set`. We have seen this when another task was reading `price` directly. Once it has happened, later calls to `rate.Set` don't always reach `page` either.
- `offer.Get()` returns a result that was calculated with the old `rate`. We have seen this when `rate` changed while `offer` was being recalculated and another task was reading `price`.

**Expected:** once the `Set` and the reads that ran at the same time have finished, `Get()` on every memo returns the value that follows from the current signals.
