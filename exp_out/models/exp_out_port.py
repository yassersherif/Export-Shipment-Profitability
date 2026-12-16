# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class ExpOutPort(models.Model):
    _name = 'exp.out.port'
    _description = 'Export Port'
    _order = 'country_id, name'
    _rec_names_search = ['code', 'name', 'unlocode_name']

    code = fields.Char(
        string='UN/LOCODE', size=5, index=True, copy=False,
        help="UN/LOCODE code of the port, five characters: the two letter country "
             "code followed by the three character location code, for example "
             "EGALY for Alexandria. Codes come from the UNECE UN/LOCODE list.")
    name = fields.Char(
        string='Port Name', required=True, index=True, translate=True,
        help="Common English name of the port, as it is written on export documents.")
    unlocode_name = fields.Char(
        string='UN/LOCODE Name',
        help="Name of the location as published in the UNECE UN/LOCODE list. Kept so "
             "the record can be traced back to the source when the common name differs.")
    country_id = fields.Many2one(
        'res.country', string='Country', index=True, ondelete='restrict',
        help="Country of the port. Left empty only on a port created from free text "
             "during an upgrade, where the country was never recorded.")
    port_type = fields.Selection(
        selection=[
            ('sea', 'Sea'),
            ('air', 'Air'),
            ('inland', 'Inland'),
        ],
        string='Type', required=True, default='sea', index=True)
    notes = fields.Char(string='Notes')
    active = fields.Boolean(string='Active', default=True)
    shipment_count = fields.Integer(
        string='Shipments', compute='_compute_shipment_count')

    _check_code_unique = models.Constraint(
        'UNIQUE(code)',
        'This UN/LOCODE code is already used by another port.',
    )

    # ------------------------------------------------------------------
    # Display and search
    # ------------------------------------------------------------------
    @api.depends('code', 'name', 'country_id')
    def _compute_display_name(self):
        for port in self:
            if port.code:
                port.display_name = '%s - %s' % (port.code, port.name or '')
            else:
                port.display_name = port.name or ''

    @api.constrains('code')
    def _check_code_format(self):
        for port in self:
            if not port.code:
                continue
            code = port.code.strip().upper()
            if len(code) != 5 or not code[:2].isalpha() or not code[2:].isalnum():
                raise ValidationError(_(
                    "%(code)s is not a valid UN/LOCODE code. It is five characters: two "
                    "letters for the country, then three letters or digits, for example "
                    "EGALY.", code=port.code))

    @api.model
    def name_search(self, name='', domain=None, operator='ilike', limit=100):
        """Also match a code typed the way documents print it, as "EG ALY"."""
        result = super().name_search(name, domain=domain, operator=operator, limit=limit)
        if name and ' ' in name.strip():
            extra = super().name_search(
                name.replace(' ', ''), domain=domain, operator=operator, limit=limit)
            seen = {record_id for record_id, _label in result}
            result += [(record_id, label) for record_id, label in extra
                       if record_id not in seen]
        return result

    @api.model
    def _clean_code(self, values):
        """Store the code in the canonical upper case, without spaces."""
        code = values.get('code')
        if code:
            values['code'] = code.replace(' ', '').upper()
        return values

    @api.model_create_multi
    def create(self, vals_list):
        return super().create([self._clean_code(dict(vals)) for vals in vals_list])

    def write(self, vals):
        return super().write(self._clean_code(dict(vals)))

    # ------------------------------------------------------------------
    # Smart button
    # ------------------------------------------------------------------
    def _compute_shipment_count(self):
        Shipment = self.env['exp.out.shipment']
        for port in self:
            port.shipment_count = Shipment.search_count([
                '|', ('loading_port_id', '=', port.id),
                ('destination_port_id', '=', port.id),
            ])

    def action_view_shipments(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id(
            'exp_out.action_exp_out_shipment')
        action['domain'] = [
            '|', ('loading_port_id', '=', self.id),
            ('destination_port_id', '=', self.id),
        ]
        action['context'] = {'create': False}
        return action
