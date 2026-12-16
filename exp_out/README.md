# exp_out — دليل الشغل على الموديول

شحنة تصدير مربوطة بأمر بيع، بتكاليف مقدّرة وفعلية لكل فئة، والربح والفرق بينهم.
كل حاجة تحت الشحنة (البيع، التسليم، الفاتورة، المخزون) بتفضل موديلات أودو الأصلية — الموديول بيضيف طبقة الربحية بس.

---

## 1) Dev Roadmap :

| الملف | فيه إيه |
|---|---|
| `__manifest__.py` | البيانات الأساسية + ترتيب تحميل الـXML |
| `models/exp_out_shipment.py` | الموديل الرئيسي: الشحنة، الحالات، الحسابات، التقرير |
| `models/exp_out_shipment_cost.py` | بنود التكلفة الفعلية + الثابت `COST_CATEGORIES` |
| `models/exp_out_shipment_estimate.py` | بنود التكلفة المقدّرة (بند لكل فئة) |
| `models/exp_out_port.py` | ماستر المواني (UN/LOCODE) |
| `models/sale_order.py` | يضيف `export_shipment_ids` + زرار Export Shipment اللي بيعمل شحنة من الأمر + زرار الشحنات |
| `views/*.xml` | list / form / search / pivot لكل موديل + القوائم |
| `report/exp_out_report.xml` | تقرير QWeb PDF للربحية |
| `data/exp_out_ports.xml` | 70 ميناء (مصرية + وجهات) |
| `data/exp_out_sequence.xml` | سيكوينس `exp.out.shipment` |
| `security/` | مجموعات Export / User و Manager + القواعد + ACL |
| `migrations/19.0.2.0.0/` | ترحيل المواني من نص حر لماستر + تحويل التقدير القديم لبنود |
| `tests/test_exp_out_shipment.py` | تيستات post_install |

---

## 2) الموديلات والعلاقات

```

**exp.out.shipment** — `name` (سيكوينس)، `sale_order_id` (إجباري)، `partner_id` (بياخده من الأمر)، `status`، المواني، الحاوية، الـ Incoterm، الناقل، B/L، تواريخ مخططة وفعلية، ومبالغ محسوبة: `estimated_cost`, `actual_cost`, `revenue_amount`, `estimated_profit`, `actual_profit`, `margin_pct`, `variance_amount`, `variance_pct`.

**exp.out.shipment.cost** — `category`, `amount`, `currency_id`, `date`, `vendor_bill_id` (اختياري)، و`amount_company_currency` محسوب بسعر تاريخ التكلفة.

**exp.out.shipment.estimate** — نفس الفئات، `amount` و`amount_company_currency`، وبيحسب `actual_amount` و`variance_amount` و`variance_pct` لكل فئة.

**exp.out.port** — `code` (UN/LOCODE، فريد)، `name`، `country_id`، `port_type` (sea/air/inland).

---

## 3) إزاي الشغل بيمشي

1. أمر بيع مؤكد.
2. من أمر البيع (لما يكون sale أو done) دوس **Export Shipment** → بتفتح شحنة جديدة جاهزة بالأمر والعميل، والـ`name` بيتولد من السيكوينس، وبيتولد **بند تقدير لكل فئة** أوتوماتيك (`_ensure_estimate_lines`).
3. تدخل التقدير لكل فئة في تبويب Estimated Cost.
4. في تبويب Cost Lines دوس **Copy from estimate** لو عايز تبدأ من التقدير، وبعدها صحّح مبالغ البنود على الفواتير الحقيقية (شحن، جمارك، تخليص، مناولة، نقل داخلي، بنك، غير ذلك) — كل بند بعملته.
5. الحالة: `draft → booked → in_transit → delivered`، و`cancelled` من أي حالة غير delivered.
6. الربح والفرق بيتحسبوا أوتوماتيك، وتشوفهم في قائمة الربحية أو الـpivot أو تطبع التقرير.

### المعادلات

```
revenue      = sale_order.amount_untaxed محوّل لعملة الشركة بسعر تاريخ الأمر
actual_cost  = مجموع amount_company_currency لبنود التكلفة
estimated    = مجموع amount_company_currency لبنود التقدير
actual_profit= revenue - actual_cost
margin_%     = actual_profit / revenue × 100
variance     = estimated - actual      (موجب = التكلفة أقل من المتوقع)
```

---

## 3.1) الأزرار والاختصارات اللي اتضافت

| فين | إيه | بيعمل إيه |
|---|---|---|
| أمر بيع (sale/done) | **Export Shipment** | يعمل شحنة جديدة مربوطة بالأمر والعميل ويفتحها |
| أمر بيع | **Shipments** (إحصائي) | يفتح شحنات الأمر، بيظهر لما يكون فيه شحنات |
| الشحنة ← Cost Lines | **Copy from estimate** | يعمل بند تكلفة لكل فئة عندها تقدير ومفيهاش بند فعلي، بنفس المبلغ والعملة |
| الشحنة ← Estimated Cost | **Add missing categories** | يضيف بند تقدير ناقص لأي فئة |
| قائمة الشحنات | فلاتر: Loss Making / Cost Over Estimate 10% / Arrived Late | فلترة سريعة على الخسارة والانحراف والتأخير |

**الـstatusbar مش clickable عن قصد.** أودو لما بتدوس على الحالة بيكتب القيمة ويحفظ على طول من غير ما يعدّي على الأزرار، فكان ممكن شحنة `draft` تتحول `delivered` وتتخطى الشروط. الحالة بتتحرك بأزرار الهيدر بس: Confirm Booking ← Start Transit ← Mark Delivered، وCancel / Reset to Draft.

---

## 4) قواعد لازم تفتكرها وانت بتعدّل

- **متعملش بنود تقدير بإيدك لكل الفئات** — `_ensure_estimate_lines` بتعملهم، وفيه قيد `UNIQUE(shipment_id, category)` هيرفض التكرار. عدّل الـ`amount` على البند الموجود.
- **التحويل للعملة** بيحصل في `amount_company_currency` بس، وكل الحسابات فوقه. متجمعش `amount` مباشرة.
- **فئة جديدة** = سطر في `COST_CATEGORIES` في `exp_out_shipment_cost.py`. بعدها اعمل upgrade، والشحنات القديمة تنضافلها البند بالفئة الجديدة من زر `action_add_missing_categories` (أو migration لو عايزه أوتوماتيك).
- **حالة جديدة** = عدّل `status` selection + أضف `action_*` + زر في الـform + خد بالك من `_compute_profitability` لو ليها تأثير.
- **عمود جديد في التقرير** = أضف method بترجع list of dicts زي `_get_category_comparison`، واستدعيها من الـQWeb.
- **الأرقام كلها بعملة الشركة** في الشحنة والتقارير، حتى لو البند بالدولار.
- **متخليش الـstatusbar clickable** — هيتخطى `action_book` / `action_start_transit` / `action_mark_delivered` ويسمح بحالات مش منطقية.
- **Copy from estimate مش بيلمس البنود الموجودة** — بيضيف بس الفئات اللي عندها تقدير ومفيهاش تكلفة فعلية.

