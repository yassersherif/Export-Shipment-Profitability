# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError

from .exp_out_shipment_cost import COST_CATEGORIES


class ExpOutShipmentEstimate(models.Model):
    _name = 'exp.out.shipment.estimate'
    _description = 'Export Shipment Estimated Cost'
    _order = 'id'
    _check_company_auto = True

    shipment_id = fields.Many2one(
        'exp.out.shipment', string='Shipment', required=True,
        ondelete='cascade', index=True)
    company_id = fields.Many2one(
        'res.company', string='Company', related='shipment_id.company_id',
        store=True, readonly=True, index=True)
    company_currency_id = fields.Many2one(
        'res.currency', string='Company Currency',
        related='company_id.currency_id', store=True, readonly=True)
    currency_id = fields.Many2one(
        'res.currency', string='Currency', required=True,
        default=lambda self: self.env.company.currency_id)
    category = fields.Selection(
        selection=COST_CATEGORIES, string='Cost Category',
        required=True, default='freight', index=True)
    amount = fields.Monetary(
        string='Estimated Amount', currency_field='currency_id',
        help="What you expect this category of cost to be, in the currency above.")
    amount_company_currency = fields.Monetary(
        string='Estimated (Company)', currency_field='company_currency_id',
        store=True, compute='_compute_amount_company_currency',
        help="Estimated amount converted to the company currency at the planned "
             "departure date. This is what the shipment estimate totals.")
    date = fields.Date(
        string='Rate Date', default=fields.Date.context_today,
        help="Date used to convert the estimated amount to the company currency.")

    actual_amount = fields.Monetary(
        string='Actual', currency_field='company_currency_id',
        store=True, compute='_compute_comparison',
        help="Actual cost of this category on the shipment, from the cost lines.")
    variance_amount = fields.Monetary(
        string='Variance', currency_field='company_currency_id',
        store=True, compute='_compute_comparison',
        help="Estimated minus actual. Positive means the category cost less than planned.")
    variance_pct = fields.Float(
        string='Variance (%)', digits=(16, 2), store=True,
        compute='_compute_comparison',
        help="Variance as a percentage of the estimated amount of the category.")

    _check_amount_positive = models.Constraint(
        'CHECK(amount >= 0)',
        'An estimated cost cannot be negative.',
    )
    _check_one_line_per_category = models.Constraint(
        'UNIQUE(shipment_id, category)',
        'A shipment can only have one estimated cost line per category.',
    )

    @api.depends('amount', 'currency_id', 'date', 'company_id', 'shipment_id')
    def _compute_amount_company_currency(self):
        for line in self:
            company = line.company_id or self.env.company
            company_currency = company.currency_id
            currency = line.currency_id or company_currency
            if not line.amount or currency == company_currency:
                line.amount_company_currency = line.amount
            else:
                date = line.date or fields.Date.context_today(line)
                line.amount_company_currency = currency._convert(
                    line.amount, company_currency, company, date)

    @api.depends(
        'category', 'amount_company_currency',
        'shipment_id.cost_line_ids.category',
        'shipment_id.cost_line_ids.amount_company_currency',
    )
    def _compute_comparison(self):
        for line in self:
            actual = sum(line.shipment_id.cost_line_ids.filtered(
                lambda cost: cost.category == line.category
            ).mapped('amount_company_currency'))
            estimated = line.amount_company_currency
            line.actual_amount = actual
            line.variance_amount = estimated - actual
            line.variance_pct = (estimated - actual) / estimated * 100.0 if estimated else 0.0

    @api.onchange('shipment_id')
    def _onchange_shipment_id(self):
        for line in self:
            if line.shipment_id:
                line.currency_id = line.shipment_id.company_id.currency_id
                if line.shipment_id.planned_departure_date:
                    line.date = line.shipment_id.planned_departure_date
