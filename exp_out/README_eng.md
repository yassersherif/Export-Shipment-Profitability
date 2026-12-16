# Export Shipment Profitability (`exp_out`)

Odoo 19 module. Phase 1 of an export management flow: it adds the one thing the
standard sale/stock flow does not give you, the actual profitability of a single
export shipment.

Version 19.0.2.0.0 adds a port master built on UN/LOCODE codes and an estimated
cost entered per category, so the estimate and the actual cost can be compared
category by category.

## What it does

* **Export shipment** (`exp.out.shipment`) tied to a sale order: shipment
  reference, sale order, customer, loading and destination port, Incoterm,
  container number and type, carrier, bill of lading, planned and actual
  departure/arrival, and a status flow (draft, booked, in transit, delivered,
  cancelled).
* **Port master** (`exp.out.port`): UN/LOCODE code, name, country and type
  (sea, air, inland). Both port fields on the shipment are links to it, and the
  field searches on the code, the port name and the official UN/LOCODE name, so
  `EGALY`, `EG ALY` and `Alexandria` all find the same port.
* **Estimated cost by category** (`exp.out.shipment.estimate`): one line per
  cost category, in the same categories as the actual cost, each in its own
  currency and converted to the company currency. Every shipment gets a line per
  category when it is created.
* **Shipment cost lines** (`exp.out.shipment.cost`): description, category
  (freight, customs duties, clearance, handling, inland transport, bank charges,
  other), amount, currency, cost date, document reference, and an optional link
  to the vendor bill the cost came from.
* **Estimated vs actual profitability** per shipment: revenue from the sale
  order, estimated cost (the total of the estimate lines), actual cost from the
  cost lines, estimated profit, actual profit, margin percentage, and the
  variance between estimate and actual.
* **Per category comparison**: on the shipment form each estimate line shows
  the actual cost of its category, the variance and the variance percentage.
  A **Profitability by Category** list and pivot shows the same figures across
  shipments, and the PDF report prints the table for one shipment.
* **Views**: shipment form and list, cost line list/form, a Profitability list
  with totals and loss/over-estimate filters, a port list, a smart button on the
  sale order, and a printable "Shipment Profitability" PDF.

## How the numbers are computed

All amounts are in the company currency.

| Field | Formula |
| --- | --- |
| Revenue | `sale_order.amount_untaxed`, converted to the company currency at the order date |
| Estimated Cost | sum of the estimate lines' `amount_company_currency` |
| Actual Cost | sum of the cost lines' `amount_company_currency` |
| Estimated Profit | Revenue - Estimated Cost |
| Actual Profit | Revenue - Actual Cost |
| Margin (%) | Actual Profit / Revenue x 100 (0 when revenue is 0) |
| Variance | **Estimated Cost - Actual Cost** (positive = the shipment cost less than planned) |
| Variance (%) | Variance / Estimated Cost x 100 (0 when no estimate) |
| Category variance | estimated amount of the category - actual cost of the category |

Each cost line and each estimate line stores `amount` in its own currency and
`amount_company_currency`, converted with the rate of the line date. The
company-currency amount is what rolls up, so a freight invoice in EUR on a USD
company still lands correctly.

The single `estimated_cost` field on the shipment is still there and still a
stored field, now computed as the sum of the estimate lines: anything that reads
one estimated total keeps working.

## Port codes

The 70 seeded ports come from the UNECE UN/LOCODE code list
(`https://service.unece.org/trade/locode/<country>.htm`), read entry by entry in
the December 2026 version of the list. Each record keeps the code, the common
name and the official UN/LOCODE name in `unlocode_name`, so a record can be
traced back to the source.

The set is the main Egyptian export ports plus the destinations an Egyptian
exporter actually ships to: the Mediterranean, the Gulf and the Levant, Europe,
North America, Asia and East Africa.

A port can still be created without a code when an existing free-text port is
carried over by the upgrade and the text matches nothing in the master; that
record keeps the text as its name and says so in its notes.

## Difference from `stock_landed_costs`

Odoo core already has **Landed Costs** (`stock.landed_costs`). This module does
not replace it and does not touch it:

| | `stock_landed_costs` | `exp_out` |
| --- | --- | --- |
| Direction | Import | Export |
| Purpose | Capitalize freight/customs into the **stock valuation** of received goods | Measure the **profit of the shipment** |
| Attached to | Stock transfers (pickings) | Sale orders / export shipments |
| Cost lines | A product + price + a split method (equal, by qty, by weight...) | A real cost with a category, currency, date and optional vendor bill |
| Effect | Changes the unit cost of the products, creates a journal entry | No stock valuation effect, no accounting entry: it is a management/profitability record |
| Estimate vs actual | Not supported | Core of the module, per category |

An import company uses Landed Costs so that the margin per product is right. An
export company needs this module to know whether a shipment made money, which
the stock valuation cannot answer.

## Security and multi-company

* Two groups: **Export / User** (create/edit shipments, cost lines and estimates,
  read the port master) and **Export / Manager** (also delete shipments, and
  create or change ports). They imply the matching Sales groups so users can
  read sale orders.
* Multi-company record rules on the shipment, the cost lines and the estimate
  lines (`company_id in company_ids`). The port master is shared across
  companies: it is reference data, not company data.
* The shipment company drives the currency; the sale order must belong to the
  same company (`check_company`).

## Install

1. Copy the `exp_out` folder into your addons path.
2. Update the apps list, then install **Export Shipment Profitability**.
3. Add your users to **Export / User** or **Export / Manager**
   (Settings > Users). A fresh install grants the new groups to nobody, so the
   administrator has no access until you do this.

Odoo 19 only. Dependencies: `sale`, `stock`, `account`, `mail` (all core).
No core file is modified and there is no raw SQL in the module, so it is
upgrade-safe in the normal sense: it only adds models, views, security, data and
one inherited sale order view.

## Upgrade from 19.0.1.0.0

A normal module upgrade (`-u exp_out`) runs `migrations/19.0.2.0.0/`:

* **pre-migrate** copies the old `loading_port`, `destination_port` and
  `estimated_cost` columns to temporary `legacy_*` columns and drops the old
  ones, so the new columns can be created cleanly.
* **post-migrate** matches each free-text port against the port master (by
  UN/LOCODE code first, then by name) and links it; a value that matches nothing
  becomes a port record with no code. The old single estimated cost becomes an
  estimate line on the **Other** category, every shipment gets a line for each
  category it is missing, and the temporary columns are dropped.

Nothing is deleted: a shipment keeps its ports, its estimated total and its
cost lines.

## Data model

```
exp.out.shipment
  name, sale_order_id, partner_id, company_id, currency_id, status
  loading_port_id, destination_port_id, incoterm_id, container_number,
  container_type, carrier_id, bol_number
  planned_departure_date, planned_arrival_date,
  actual_departure_date, actual_arrival_date
  estimate_line_ids, estimated_cost, cost_line_ids, notes
  revenue_amount, actual_cost, estimated_profit, actual_profit,
  margin_pct, variance_amount, variance_pct   (computed, stored)

exp.out.shipment.estimate
  shipment_id, company_id, currency_id, category, amount, date,
  amount_company_currency (stored), actual_amount, variance_amount,
  variance_pct   (stored, computed from the cost lines)
  one line per shipment and category

exp.out.port
  code (UN/LOCODE), name, unlocode_name, country_id, port_type, notes, active

exp.out.shipment.cost
  shipment_id, company_id, currency_id, name, category, amount, date,
  vendor_bill_id, vendor_id, reference, amount_company_currency
```

Stored computed fields mean the profitability list and the category list can be
sorted, filtered and grouped in SQL like any other column, without a custom
report engine.

## Tests

`tests/test_exp_out_shipment.py` covers the sale order link, sequence numbering,
cost roll-up, variance and margin maths, foreign-currency conversion on cost and
estimate lines, cost grouping by category, date validation, the status flow, the
multi-company rule, the sale order smart button, the port master (seeded codes,
search by code / spaced code / name, code normalisation and validation, unique
code, smart button), the estimate lines (one per category on create, sum into
the single estimated total, unique per category, actual and variance per
category, adding missing categories back) and the per-category comparison rows.
Run with:

```
odoo-bin -d <db> -u exp_out --test-enable --stop-after-init
```

## Not in this phase

Dashboards, document generation, letters of credit and customs declarations are
deliberately out of scope.
