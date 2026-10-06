# MedTek Product-Cost Recovery Patch

## Purpose

This patch addresses the holding-cost blocker caused by simulation Product x Hub states with positive average inventory but no positive LCY unit cost.

## Cost hierarchy

1. Existing positive Product Master landed/unit cost.
2. Existing exact same-SKU + same-UOM 2025 Purchase Invoice median VALID `Unit_Cost_LCY` fallback.
3. Valid positive Product Master `Purchase Price`:
   - PHP: used directly as LCY.
   - USD/EUR: converted using the median implied LCY/foreign-currency rate observed from VALID 2025 Purchase Invoice rows.
4. Otherwise remains cost-not-ready.

Foreign-currency conversion is explicitly labeled as a project-model fallback and retains the original purchase price, currency, FX rate, converted LCY cost, and source status.

## 64-state blocker result

Using the unchanged seed-42 inventory snapshot:

- Original missing Product x Hub states: 64
- Original unresolved average on-hand quantity: 1,650.792557
- Recovered products: 28
- Recovered average on-hand quantity: 1,232.269192
- Remaining unresolved products/states: 36
- Remaining unresolved average on-hand quantity: 418.523365

The 2025 Purchase Invoice implied FX medians used by the fallback are:

- USD -> LCY: 57.98 (1,654 valid rows)
- EUR -> LCY: 62.22 (84 valid rows)

## Important residual cases

- `600-WHK-ROM-001`: positive Product Master Purchase Price 2,800 but Purchase Currency is missing. It remains unresolved.
- `803-IDE-PR1-006`: Product Master explicitly shows `USD (FOC)` and zero purchase price. It remains unresolved pending an explicit decision on whether a source-confirmed FOC acquisition cost should be allowed as a ready zero inventory value.
- The other unresolved products have no positive internal landed/purchase cost reference and are not silently assigned zero or peer-family averages.
