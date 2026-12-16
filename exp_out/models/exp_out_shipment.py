# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError

from .exp_out_shipment_cost import COST_CATEGORIES


class ExpOutShipment(models.Model):
    _name = 'exp.out.shipment'
    _description = 'Export Shipment'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'planned_departure_date desc, id desc'
    _check_company_auto = True

    # ------------------------------------------------------------------
    # Identification
    # ------------------------------------------------------------------
    name = fields.Char(
        string='Shipment Reference', required=True, copy=False, readonly=True,
        default=lambda self: _('New'), index=True, tracking=True)
    sale_order_id = fields.Many2one(
        'sale.order', string='Sale Order', required=True, ondelete='restrict',
        index=True, check_company=True, tracking=True)
    partner_id = fields.Many2one(
        'res.partner', string='Customer', compute='_compute_partner_id',
        store=True, readonly=False, precompute=True, index=True,
        help="Defaults to the customer of the sale order. Change it when the "
             "consignee on the export documents is a different partner.")
    company_id = fields.Many2one(
        'res.company', string='Company', required=True, index=True,
        default=lambda self: self.env.company)
    currency_id = fields.Many2one(
        'res.currency', string='Currency', related='company_id.currency_id',
        store=True, readonly=True, precompute=True)
    status = fields.Selection(
        selection=[
            ('draft', 'Draft'),
            ('booked', 'Booked'),
            ('in_transit', 'In Transit'),
            ('delivered', 'Delivered'),
            ('cancelled', 'Cancelled'),
        ],
        string='Status', default='draft', required=True, copy=False,
        index=True, tracking=True)

    # ------------------------------------------------------------------
    # Shipment details
    # ------------------------------------------------------------------
    loading_port_id = fields.Many2one(
        'exp.out.port', string='Loading Port', tracking=True,
        ondelete='restrict', index=True,
        help="Port where the goods are loaded. Search by UN/LOCODE code or by name.")
    destination_port_id = fields.Many2one(
        'exp.out.port', string='Destination Port', tracking=True,
        ondelete='restrict', index=True,
        help="Port of discharge. Search by UN/LOCODE code or by name.")
    incoterm_id = fields.Many2one(
        'account.incoterms', string='Incoterm', tracking=True)
    container_number = fields.Char(string='Container Number', tracking=True)
    container_type = fields.Selection(
        selection=[
            ('20gp', "20' Dry"),
            ('40gp', "40' Dry"),
            ('40hc', "40' High Cube"),
            ('20rf', "20' Reefer"),
            ('40rf', "40' Reefer"),
            ('20ot', "20' Open Top"),
            ('40ot', "40' Open Top"),
            ('lcl', 'LCL / Groupage'),
            ('other', 'Other'),
        ],
        string='Container Type', tracking=True)
    carrier_id = fields.Many2one(
        'res.partner', string='Carrier', tracking=True,
        domain="[('is_company', '=', True)]")
    bol_number = fields.Char(string='Bill of Lading No.', tracking=True)
    planned_departure_date = fields.Date(string='Planned Departure', tracking=True)
    planned_arrival_date = fields.Date(string='Planned Arrival', tracking=True)
    actual_departure_date = fields.Date(string='Actual Departure', tracking=True)
    actual_arrival_date = fields.Date(string='Actual Arrival', tracking=True)

    # ------------------------------------------------------------------
    # Costs and profitability (all amounts in the company currency)
    # ------------------------------------------------------------------
    estimate_line_ids = fields.One2many(
        'exp.out.shipment.estimate', 'shipment_id',
        string='Estimated Cost by Category', copy=True)
    estimated_cost = fields.Monetary(
        string='Estimated Cost', currency_field='currency_id', tracking=True,
        store=True, compute='_compute_estimated_cost',
        help="Total of the estimated cost lines, in the company currency. It is kept "
             "as a single amount so anything that reads one estimated total keeps "
             "working, but the estimate itself is entered per category.")
    cost_line_ids = fields.One2many(
        'exp.out.shipment.cost', 'shipment_id', string='Cost Lines', copy=True)
    cost_line_count = fields.Integer(
        string='Cost Line Count', compute='_compute_cost_line_count')
    revenue_amount = fields.Monetary(
        string='Revenue', currency_field='currency_id', store=True,
        compute='_compute_profitability', tracking=True,
        help="Untaxed amount of the sale order, converted to the company "
             "currency at the order date.")
    actual_cost = fields.Monetary(
        string='Actual Cost', currency_field='currency_id', store=True,
        compute='_compute_profitability', tracking=True)
    estimated_profit = fields.Monetary(
        string='Estimated Profit', currency_field='currency_id', store=True,
        compute='_compute_profitability')
    actual_profit = fields.Monetary(
        string='Actual Profit', currency_field='currency_id', store=True,
        compute='_compute_profitability', tracking=True)
    margin_pct = fields.Float(
        string='Margin (%)', digits=(16, 2), store=True,
        compute='_compute_profitability',
        help="Actual profit as a percentage of revenue.")
    variance_amount = fields.Monetary(
        string='Variance', currency_field='currency_id', store=True,
        compute='_compute_profitability',
        help="Estimated cost minus actual cost. Positive means the shipment "
             "cost less than planned.")
    variance_pct = fields.Float(
        string='Variance (%)', digits=(16, 2), store=True,
        compute='_compute_profitability',
        help="Variance as a percentage of the estimated cost.")
    notes = fields.Text(string='Notes')

    _check_estimated_cost_positive = models.Constraint(
        'CHECK(estimated_cost >= 0)',
        'The estimated cost of a shipment cannot be negative.',
    )

    # ------------------------------------------------------------------
    # Computes
    # ------------------------------------------------------------------
    @api.depends('sale_order_id.partner_id')
    def _compute_partner_id(self):
        for shipment in self:
            shipment.partner_id = shipment.sale_order_id.partner_id

    def _compute_cost_line_count(self):
        for shipment in self:
            shipment.cost_line_count = len(shipment.cost_line_ids)

    @api.depends('estimate_line_ids.amount_company_currency')
    def _compute_estimated_cost(self):
        for shipment in self:
            shipment.estimated_cost = sum(
                shipment.estimate_line_ids.mapped('amount_company_currency'))

    @api.depends(
        'sale_order_id.amount_untaxed', 'sale_order_id.currency_id',
        'sale_order_id.date_order', 'company_id', 'estimated_cost',
        'cost_line_ids.amount_company_currency',
    )
    def _compute_profitability(self):
        for shipment in self:
            company = shipment.company_id or self.env.company
            currency = company.currency_id
            order = shipment.sale_order_id

            revenue = 0.0
            if order and order.amount_untaxed:
                order_date = order.date_order.date() if order.date_order else None
                revenue = order.currency_id._convert(
                    order.amount_untaxed, currency, company, order_date)

            actual_cost = sum(shipment.cost_line_ids.mapped('amount_company_currency'))
            estimated_cost = shipment.estimated_cost

            shipment.revenue_amount = revenue
            shipment.actual_cost = actual_cost
            shipment.estimated_profit = revenue - estimated_cost
            shipment.actual_profit = revenue - actual_cost
            shipment.margin_pct = (shipment.actual_profit / revenue * 100.0) if revenue else 0.0
            shipment.variance_amount = estimated_cost - actual_cost
            shipment.variance_pct = (
                shipment.variance_amount / estimated_cost * 100.0) if estimated_cost else 0.0

    # ------------------------------------------------------------------
    # CRUD
    # ------------------------------------------------------------------
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('name') or vals['name'] == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code('exp.out.shipment') or _('New')
        shipments = super().create(vals_list)
        shipments._ensure_estimate_lines()
        return shipments

    # ------------------------------------------------------------------
    # Constraints
    # ------------------------------------------------------------------
    @api.constrains('planned_departure_date', 'planned_arrival_date')
    def _check_planned_dates(self):
        for shipment in self:
            if (shipment.planned_departure_date and shipment.planned_arrival_date
                    and shipment.planned_arrival_date < shipment.planned_departure_date):
                raise ValidationError(_(
                    "The planned arrival date of %(name)s cannot be before its planned departure date.",
                    name=shipment.name))

    @api.constrains('actual_departure_date', 'actual_arrival_date')
    def _check_actual_dates(self):
        for shipment in self:
            if (shipment.actual_departure_date and shipment.actual_arrival_date
                    and shipment.actual_arrival_date < shipment.actual_departure_date):
                raise ValidationError(_(
                    "The actual arrival date of %(name)s cannot be before its actual departure date.",
                    name=shipment.name))

    # ------------------------------------------------------------------
    # Status flow
    # ------------------------------------------------------------------
    def action_book(self):
        for shipment in self:
            if shipment.status != 'draft':
                raise UserError(_(
                    "%(name)s is not in draft, it cannot be booked.", name=shipment.name))
            shipment.status = 'booked'
        return True

    def action_start_transit(self):
        for shipment in self:
            if shipment.status != 'booked':
                raise UserError(_(
                    "%(name)s is not booked, it cannot be put in transit.", name=shipment.name))
            shipment.status = 'in_transit'
        return True

    def action_mark_delivered(self):
        for shipment in self:
            if shipment.status != 'in_transit':
                raise UserError(_(
                    "%(name)s is not in transit, it cannot be marked as delivered.", name=shipment.name))
            shipment.status = 'delivered'
        return True

    def action_cancel(self):
        for shipment in self:
            if shipment.status == 'delivered':
                raise UserError(_(
                    "%(name)s is already delivered and cannot be cancelled.", name=shipment.name))
            shipment.status = 'cancelled'
        return True

    def action_reset_draft(self):
        for shipment in self:
            if shipment.status == 'cancelled':
                shipment.status = 'draft'
        return True

    # ------------------------------------------------------------------
    # Estimated cost per category
    # ------------------------------------------------------------------
    def _ensure_estimate_lines(self):
        """Give the shipment one estimate line per cost category.

        Called when a shipment is created and by the upgrade script, so the
        estimate can always be compared with the actual cost category by
        category, even when a shipment never had an estimate entered.
        """
        Estimate = self.env['exp.out.shipment.estimate']
        for shipment in self:
            existing = set(shipment.estimate_line_ids.mapped('category'))
            missing = [code for code, _label in COST_CATEGORIES if code not in existing]
            if missing:
                Estimate.create([
                    {'shipment_id': shipment.id, 'category': code}
                    for code in missing
                ])

    def action_copy_estimate_to_costs(self):
        """Create the actual cost lines from the estimate.

        One cost line per estimated category that has no cost line yet, with the
        estimated amount and currency, so the real invoices only have to be
        corrected instead of typed from scratch.
        """
        self.ensure_one()
        labels = dict(COST_CATEGORIES)
        existing = set(self.cost_line_ids.mapped('category'))
        date = (self.actual_departure_date or self.planned_departure_date
                or fields.Date.context_today(self))
        vals_list = []
        for line in self.estimate_line_ids:
            if line.category in existing or not line.amount:
                continue
            vals_list.append({
                'shipment_id': self.id,
                'name': labels.get(line.category, line.category),
                'category': line.category,
                'amount': line.amount,
                'currency_id': (line.currency_id or self.currency_id).id,
                'date': date,
                'reference': _('From estimate'),
            })
        if not vals_list:
            raise UserError(_(
                "Nothing to copy: every estimated category already has a cost line, "
                "or the estimate is empty."))
        self.env['exp.out.shipment.cost'].create(vals_list)
        return True

    def action_add_missing_categories(self):
        self.ensure_one()
        self._ensure_estimate_lines()
        return True

    # ------------------------------------------------------------------
    # Reporting helpers
    # ------------------------------------------------------------------
    def _get_cost_by_category(self):
        """Return the actual cost of the shipment grouped by cost category.

        Used by the profitability report. Amounts are in the company currency.
        """
        self.ensure_one()
        category_labels = dict(
            self.env['exp.out.shipment.cost']._fields['category'].selection)
        totals = {}
        for line in self.cost_line_ids:
            totals[line.category] = totals.get(line.category, 0.0) + line.amount_company_currency
        actual_cost = sum(totals.values())
        result = []
        for code, amount in sorted(totals.items(), key=lambda item: -item[1]):
            result.append({
                'code': code,
                'label': category_labels.get(code, code),
                'amount': amount,
                'share': (amount / actual_cost * 100.0) if actual_cost else 0.0,
            })
        return result

    def _get_category_comparison(self):
        """Return estimated, actual and variance per cost category.

        Rows are ordered like the cost categories and skip categories that have
        neither an estimate nor an actual cost. Amounts are in the company
        currency. Used by the profitability report.
        """
        self.ensure_one()
        labels = dict(COST_CATEGORIES)
        estimated = {}
        for line in self.estimate_line_ids:
            estimated[line.category] = (
                estimated.get(line.category, 0.0) + line.amount_company_currency)
        actual = {}
        for line in self.cost_line_ids:
            actual[line.category] = (
                actual.get(line.category, 0.0) + line.amount_company_currency)
        total_actual = sum(actual.values())
        result = []
        for code, label in COST_CATEGORIES:
            est = estimated.get(code, 0.0)
            act = actual.get(code, 0.0)
            if not est and not act:
                continue
            result.append({
                'code': code,
                'label': labels.get(code, code),
                'estimated': est,
                'actual': act,
                'variance': est - act,
                'variance_pct': (est - act) / est * 100.0 if est else 0.0,
                'share': act / total_actual * 100.0 if total_actual else 0.0,
            })
        return result

    def action_view_cost_lines(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('exp_out.action_exp_out_shipment_cost')
        action['domain'] = [('shipment_id', '=', self.id)]
        action['context'] = {
            'default_shipment_id': self.id,
            'default_company_id': self.company_id.id,
        }
        return action
