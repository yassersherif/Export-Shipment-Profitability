# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models, _


COST_CATEGORIES = [
    ('freight', 'Freight'),
    ('customs', 'Customs Duties'),
    ('clearance', 'Clearance'),
    ('handling', 'Handling'),
    ('inland', 'Inland Transport'),
    ('bank', 'Bank Charges'),
    ('other', 'Other'),
]


class ExpOutShipmentCost(models.Model):
    _name = 'exp.out.shipment.cost'
    _description = 'Export Shipment Cost'
    _order = 'date, id'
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
    name = fields.Char(string='Description', required=True)
    category = fields.Selection(
        selection=COST_CATEGORIES,
        string='Cost Category', required=True, default='freight', index=True)
    amount = fields.Monetary(
        string='Amount', currency_field='currency_id', required=True)
    amount_company_currency = fields.Monetary(
        string='Amount (Company)', currency_field='company_currency_id',
        store=True, compute='_compute_amount_company_currency',
        help="Amount converted to the company currency at the cost date. "
             "This is what rolls up into the shipment actual cost.")
    date = fields.Date(
        string='Cost Date', required=True, index=True,
        default=fields.Date.context_today)
    vendor_bill_id = fields.Many2one(
        'account.move', string='Vendor Bill', index='btree_not_null',
        ondelete='set null', check_company=True,
        domain="[('move_type', 'in', ('in_invoice', 'in_refund'))]",
        help="Optional link to the vendor bill this cost was taken from.")
    vendor_id = fields.Many2one(
        'res.partner', string='Vendor', related='vendor_bill_id.partner_id',
        store=True, readonly=True)
    reference = fields.Char(
        string='Document Reference',
        help="Bill of lading, debit note or vendor document reference for this cost.")

    _check_amount_positive = models.Constraint(
        'CHECK(amount >= 0)',
        'A shipment cost line cannot have a negative amount.',
    )

    @api.depends('amount', 'currency_id', 'date', 'company_id')
    def _compute_amount_company_currency(self):
        for line in self:
            company = line.company_id or self.env.company
            company_currency = company.currency_id
            currency = line.currency_id or company_currency
            if not line.amount or currency == company_currency:
                line.amount_company_currency = line.amount
            else:
                line.amount_company_currency = currency._convert(
                    line.amount, company_currency, company,
                    line.date or fields.Date.context_today(line))

    @api.onchange('shipment_id')
    def _onchange_shipment_id(self):
        for line in self:
            if line.shipment_id:
                line.currency_id = line.shipment_id.company_id.currency_id

    @api.onchange('vendor_bill_id')
    def _onchange_vendor_bill_id(self):
        for line in self:
            bill = line.vendor_bill_id
            if not bill:
                continue
            if not line.name:
                line.name = bill.name
            if not line.amount:
                line.amount = bill.amount_total
            if bill.currency_id:
                line.currency_id = bill.currency_id
            if bill.invoice_date:
                line.date = bill.invoice_date
