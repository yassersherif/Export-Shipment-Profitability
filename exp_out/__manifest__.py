# Part of Odoo. See LICENSE file for full copyright and licensing details.
{
    'name': 'Export Shipment Profitability',
    'version': '19.0.2.0.5',
    'summary': 'Export shipments linked to sale orders, with actual cost and profit against the estimate',
    'description': """
Export Shipment Profitability
=============================

It adds the one piece the standard
Odoo sale/stock flow does not cover: the profitability of a single export
shipment.

* Export shipments tied to a sale order (ports, Incoterm, container, carrier,
  bill of lading, planned and actual dates, status).
* A port master with UN/LOCODE codes, name, country and type (sea, air,
  inland), seeded with the main Egyptian export ports and the destinations an
  Egyptian exporter ships to. Both port fields on a shipment search by code or
  by name.
* Estimated cost entered category by category, in the same categories as the
  actual cost, so the estimate and the actual can be compared per category.
* Shipment cost lines by category (freight, customs, clearance, handling,
  inland transport, bank charges, other) with currency and optional vendor bill.
* Revenue, actual cost, actual profit, margin and variance per shipment, and
  estimated, actual and variance per cost category.
* Profitability list, a profitability by category list and pivot, and a
  printable shipment profitability report.

It does not replace stock_landed_costs, which capitalizes import costs into
stock valuation.
""",
    'category': 'Sales/Sales',
    'author': 'Yasser Sherif',
    'license': 'LGPL-3',
    'depends': ['sale', 'stock', 'account', 'mail'],
    'assets': {
        'web.assets_backend': [
            'exp_out/static/src/scss/exp_out.scss',
        ],
    },
    'data': [
        'security/exp_out_groups.xml',
        'security/ir.model.access.csv',
        'security/exp_out_rules.xml',
        'data/exp_out_sequence.xml',
        'data/exp_out_ports.xml',
        'views/exp_out_shipment_views.xml',
        'views/exp_out_shipment_cost_views.xml',
        'views/exp_out_shipment_estimate_views.xml',
        'views/exp_out_port_views.xml',
        'views/sale_order_views.xml',
        'report/exp_out_report.xml',
        'views/exp_out_menus.xml',
    ],
    'installable': True,
    'application': True,
    'auto_install': False,
}
