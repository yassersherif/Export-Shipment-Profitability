# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    export_shipment_ids = fields.One2many(
        'exp.out.shipment', 'sale_order_id', string='Export Shipments')
    export_shipment_count = fields.Integer(
        string='Shipment Count', compute='_compute_export_shipment_count')

    @api.depends('export_shipment_ids')
    def _compute_export_shipment_count(self):
        for order in self:
            order.export_shipment_count = len(order.export_shipment_ids)

    def action_view_export_shipments(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('exp_out.action_exp_out_shipment')
        action['domain'] = [('sale_order_id', '=', self.id)]
        action['context'] = {
            'default_sale_order_id': self.id,
            'default_partner_id': self.partner_id.id,
            'default_company_id': self.company_id.id,
        }
        return action

    def action_create_export_shipment(self):
        """Create an export shipment for this order and open it."""
        self.ensure_one()
        shipment = self.env['exp.out.shipment'].create({
            'sale_order_id': self.id,
            'partner_id': self.partner_id.id,
            'company_id': self.company_id.id,
        })
        action = self.env['ir.actions.act_window']._for_xml_id('exp_out.action_exp_out_shipment')
        action.update({
            'res_id': shipment.id,
            'view_mode': 'form',
            'views': [(False, 'form')],
            'target': 'current',
        })
        return action
