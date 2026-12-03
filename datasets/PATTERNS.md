# Planted business patterns

The dataset is generated, not random noise. These patterns are planted on purpose
so the assistant can discover them through analysis.

> **Ground truth only.** This file, `backend/database/seeding/patterns.py` and the
> pattern tests are used to verify the data and to score the evaluation suite.
> Nothing here may be shown in the user interface or included in any LLM prompt.

The figures below come from the default dataset (seed 42) and are rounded. Every
pattern is asserted by `tests/integration/test_seed_patterns.py`, so a generator
change that breaks one fails the test suite.

| # | Pattern | How it is planted | Observed in the default data |
|---|---|---|---|
| 1 | **July 2026 revenue decline** | In July 2026, 5% of all orders are lost, 35% of West orders are lost on top of that, and 20% of Electronics lines are lost. August returns to normal. | Revenue falls from about 339k in June to 257k in July (-24%), below July 2025 (277k), then recovers to 369k in August. Electronics accounts for about 76% of the drop and the West region for about 56%. |
| 2 | **Declining category** | Furniture's share of order lines shrinks 4.5% per month. | Furniture revenue in April to June 2026 is about 0.87 times January to March 2025, while every other category grows. |
| 3 | **High-growth category** | Home & Kitchen's share of order lines grows 3.5% per month. | About 2.5 times its early-2025 revenue, the fastest of any category. |
| 4 | **Underperforming region** | South has 16% of customers, buys 25% less often, and loses a growing share of its orders each month. | Lowest revenue (about 11% of the total) and the lowest growth (about 1.0 times). |
| 5 | **Regional differences** | West has the most customers (34%). | West is the largest region (34% of revenue), then East (31%), Central (25%) and South (11%). |
| 6 | **Seasonality** | Order volume peaks in November and December, and dips in January and February. Electronics and Clothing peak in the holidays, and Sports & Outdoors in summer. Holiday discounts are deeper. | November 2025 revenue is about 1.4 times the September and October average. January 2026 is about 64% of December 2025. |
| 7 | **High-value customers** | 5% of customers order six times as often and buy one extra line per order. They are not flagged in the data. | The top 5% of customers generate about 32% of revenue and the top 10% about 42%. |
| 8 | **Different profit margins** | Each category has its own margin range. | Electronics has the lowest margin (about 14%) but the highest total profit. Clothing has the highest margin (about 48%). Overall margin is about 21%. Roughly 1% of lines lose money because of discounts. |
| 9 | **Returns** | Each category has its own return probability and its own mix of reasons. | About 6% of lines are returned. Clothing has the highest rate (about 11%) and Office Supplies the lowest (about 2%). Defects are the most common reason for Electronics returns. |
| 10 | **Stock levels** | About 10% of inventory rows are set below their reorder level, and Furniture is overstocked. | About 8% of rows are below reorder level. Furniture holds far more cover than any other category. |

## What the assistant should be able to find

- "Why did revenue decline in July?" should point to lower Electronics sales and
  lower West-region sales, and to fewer orders. It must not claim a reason the
  data cannot support, such as competitors or pricing.
- "Which categories are declining?" should find Furniture only.
- "Which regions are underperforming?" should find South.
- "Which customers generate the highest profit?" should show a concentrated group.

## Changing a pattern

Edit the value in `backend/database/seeding/patterns.py`, regenerate with
`python -m backend.database.seeding --reset`, and update this file. If the change
breaks a pattern test, adjust the test and the description together.
