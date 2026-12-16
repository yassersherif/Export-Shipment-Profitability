# Part of Odoo. See LICENSE file for full copyright and licensing details.

"""Keep the 19.0.1.0.0 data while the columns change type.

19.0.2.0.0 replaces the free-text loading and destination ports with links to
the port master, and replaces the single estimated cost with one estimated
cost line per category. The old values are moved to temporary columns here,
filled in by post-migrate.py, and dropped there.
"""

import logging

_logger = logging.getLogger(__name__)


def _column_exists(cr, table, column):
    cr.execute(
        "SELECT 1 FROM information_schema.columns "
        "WHERE table_name = %s AND column_name = %s", (table, column))
    return bool(cr.fetchone())


def migrate(cr, version):
    if not version:
        return

    for old, new, column_type in (
        ('loading_port', 'legacy_loading_port', 'varchar'),
        ('destination_port', 'legacy_destination_port', 'varchar'),
        ('estimated_cost', 'legacy_estimated_cost', 'numeric'),
    ):
        if not _column_exists(cr, 'exp_out_shipment', old):
            continue
        if not _column_exists(cr, 'exp_out_shipment', new):
            cr.execute('ALTER TABLE exp_out_shipment ADD COLUMN "%s" %s' % (new, column_type))
        cr.execute(
            'UPDATE exp_out_shipment SET "%s" = "%s"' % (new, old))
        # Dropping the old column also drops the check constraint it carried,
        # so the ORM can create the new column and constraint cleanly.
        cr.execute('ALTER TABLE exp_out_shipment DROP COLUMN "%s"' % old)
        _logger.info("exp_out: moved exp_out_shipment.%s to %s", old, new)
