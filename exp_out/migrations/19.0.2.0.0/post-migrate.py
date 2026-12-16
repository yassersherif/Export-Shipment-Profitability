# Part of Odoo. See LICENSE file for full copyright and licensing details.

"""Turn the old free-text ports and single estimate into master data.

* A free-text port is matched against the port master by UN/LOCODE code first,
  then by name. A value that matches nothing becomes a port record with no
  code, named as it was typed, so the shipment keeps the information it had.
* The old single estimated cost becomes one estimate line on the "Other"
  category, and every shipment gets a line for each category it is missing.
"""

import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)

LEGACY_NOTE = ("Created from the free-text port of an earlier shipment during "
               "the upgrade to 19.0.2.0.0. The country was never recorded.")


def _find_port(Port, text):
    """Return the one port a piece of free text clearly names, or nothing.

    A match is only accepted when it is unambiguous: two ports can share a name
    (Tripoli is in Lebanon and in Libya), and guessing there would put the wrong
    port on a shipment.
    """
    text = (text or '').strip()
    if not text:
        return Port.browse()
    for domain in (
        [('code', '=ilike', text.replace(' ', ''))],
        [('name', '=ilike', text)],
        ['|', ('name', 'ilike', text), ('unlocode_name', 'ilike', text)],
    ):
        matches = Port.search(domain, limit=2)
        if len(matches) == 1:
            return matches
        if len(matches) > 1:
            _logger.info(
                "exp_out: %r matches several ports, it is kept as its own port record", text)
            return Port.browse()
    return Port.browse()


def _port_for_text(Port, text):
    text = (text or '').strip()
    if not text:
        return Port.browse()
    port = _find_port(Port, text)
    if port:
        return port
    return Port.create({
        'name': text[:128],
        'port_type': 'sea',
        'notes': LEGACY_NOTE,
    })


def migrate(cr, version):
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    Shipment = env['exp.out.shipment']
    Port = env['exp.out.port']
    Estimate = env['exp.out.shipment.estimate']

    cr.execute("""
        SELECT id, legacy_loading_port, legacy_destination_port, legacy_estimated_cost
        FROM exp_out_shipment
    """)
    rows = cr.fetchall()

    touched = []
    for shipment_id, loading_text, destination_text, estimated in rows:
        shipment = Shipment.browse(shipment_id)
        touched.append(shipment_id)
        vals = {}
        if loading_text and not shipment.loading_port_id:
            port = _port_for_text(Port, loading_text)
            if port:
                vals['loading_port_id'] = port.id
        if destination_text and not shipment.destination_port_id:
            port = _port_for_text(Port, destination_text)
            if port:
                vals['destination_port_id'] = port.id
        if vals:
            shipment.write(vals)
        if estimated and estimated > 0 and not shipment.estimate_line_ids:
            Estimate.create({
                'shipment_id': shipment.id,
                'category': 'other',
                'amount': estimated,
            })
            _logger.info(
                "exp_out: shipment %s kept its estimated cost of %s on the Other category",
                shipment.name, estimated)

    if touched:
        shipments = Shipment.browse(touched)
        shipments._ensure_estimate_lines()
        shipments._compute_estimated_cost()
        env.flush_all()

    for column in ('legacy_loading_port', 'legacy_destination_port', 'legacy_estimated_cost'):
        cr.execute('ALTER TABLE exp_out_shipment DROP COLUMN IF EXISTS "%s"' % column)

    _logger.info("exp_out: upgrade to 19.0.2.0.0 done for %s shipments", len(touched))
