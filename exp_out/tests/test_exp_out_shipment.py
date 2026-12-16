# Part of Odoo. See LICENSE file for full copyright and licensing details.

from psycopg2 import IntegrityError

from odoo import fields
from odoo.exceptions import UserError, ValidationError
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestExpOutShipment(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.partner = cls.env['res.partner'].create({'name': 'Genoa Import Srl'})
        cls.product = cls.env['product.product'].create({
            'name': 'Cotton Yarn',
            'type': 'consu',
            'list_price': 1000.0,
        })
        cls.order = cls.env['sale.order'].create({
            'partner_id': cls.partner.id,
            'order_line': [(0, 0, {
                'product_id': cls.product.id,
                'product_uom_qty': 10.0,
                'price_unit': 1000.0,
                'tax_ids': [(5, 0, 0)],
            })],
        })
        cls.order.action_confirm()
        cls.Shipment = cls.env['exp.out.shipment']
        cls.Port = cls.env['exp.out.port']
        cls.Estimate = cls.env['exp.out.shipment.estimate']
        cls.alexandria = cls.env.ref('exp_out.port_egaly')
        cls.genoa = cls.env.ref('exp_out.port_itgoa')

    def _create_shipment(self, **kwargs):
        vals = {
            'sale_order_id': self.order.id,
            'loading_port_id': self.alexandria.id,
            'destination_port_id': self.genoa.id,
        }
        vals.update(kwargs)
        return self.Shipment.create(vals)

    def _set_estimate(self, shipment, category, amount, currency=None):
        line = shipment.estimate_line_ids.filtered(lambda l: l.category == category)
        self.assertTrue(line, "no estimate line for category %s" % category)
        vals = {'amount': amount}
        if currency:
            vals['currency_id'] = currency.id
        line.write(vals)
        return line

    # ------------------------------------------------------------------
    # Basics
    # ------------------------------------------------------------------
    def test_shipment_from_sale_order(self):
        shipment = self._create_shipment()
        self.assertTrue(shipment.name.startswith('EXP/'))
        self.assertEqual(shipment.partner_id, self.partner)
        self.assertEqual(shipment.company_id, self.company)
        self.assertEqual(shipment.currency_id, self.company.currency_id)
        self.assertEqual(shipment.status, 'draft')
        self.assertAlmostEqual(shipment.revenue_amount, 10000.0, 2)
        self.assertAlmostEqual(shipment.actual_cost, 0.0, 2)
        self.assertAlmostEqual(shipment.actual_profit, 10000.0, 2)
        self.assertAlmostEqual(shipment.margin_pct, 100.0, 2)

    def test_sequence_increments(self):
        first = self._create_shipment()
        second = self._create_shipment()
        self.assertNotEqual(first.name, second.name)
        self.assertEqual(second.name, 'EXP/%04d' % (int(first.name.split('/')[-1]) + 1))

    def test_revenue_follows_sale_order(self):
        shipment = self._create_shipment()
        self.order.order_line.write({'price_unit': 1500.0})
        self.assertAlmostEqual(shipment.revenue_amount, 15000.0, 2)

    # ------------------------------------------------------------------
    # Port master
    # ------------------------------------------------------------------
    def test_port_record(self):
        self.assertEqual(self.alexandria.code, 'EGALY')
        self.assertEqual(self.alexandria.country_id.code, 'EG')
        self.assertEqual(self.alexandria.port_type, 'sea')
        self.assertEqual(self.alexandria.display_name, 'EGALY - Alexandria')
        self.assertEqual(self.genoa.country_id.code, 'IT')

    def test_seeded_ports(self):
        ports = self.Port.search([])
        self.assertGreaterEqual(len(ports), 70)
        egyptian = ports.filtered(lambda p: p.country_id.code == 'EG')
        self.assertGreaterEqual(len(egyptian), 10)
        self.assertTrue(ports.filtered(lambda p: p.port_type == 'air'))
        self.assertTrue(ports.filtered(lambda p: p.port_type == 'inland'))
        # every port that carries a code carries a five character UN/LOCODE code
        for port in ports.filtered('code'):
            self.assertEqual(len(port.code), 5, port.display_name)
        self.assertGreaterEqual(len(ports.filtered('code')), 70)

    def test_port_search_by_code_and_name(self):
        by_code = self.Port.name_search('EGALY')
        self.assertIn(self.alexandria.id, [res[0] for res in by_code])
        by_name = self.Port.name_search('Alexandria')
        self.assertIn(self.alexandria.id, [res[0] for res in by_name])
        # a code typed with a space, as it is printed on documents
        by_spaced_code = self.Port.name_search('EG ALY')
        self.assertIn(self.alexandria.id, [res[0] for res in by_spaced_code])

    def test_port_code_is_normalised(self):
        port = self.Port.create({'code': 'eg tst', 'name': 'Test Port', 'country_id': self.alexandria.country_id.id})
        self.assertEqual(port.code, 'EGTST')

    def test_port_code_format_is_checked(self):
        with self.assertRaises(ValidationError):
            self.Port.create({'code': 'EG1', 'name': 'Bad code'})

    def test_port_code_is_unique(self):
        with self.assertRaises(IntegrityError):
            with self.env.cr.savepoint():
                self.Port.create({'code': 'EGALY', 'name': 'Another Alexandria'})

    def test_port_smart_button(self):
        before = self.alexandria.shipment_count
        shipment = self._create_shipment()
        self.env.invalidate_all()
        self.assertEqual(self.alexandria.shipment_count, before + 1)
        action = self.alexandria.action_view_shipments()
        self.assertIn(('loading_port_id', '=', self.alexandria.id), action['domain'])
        self.assertEqual(shipment.loading_port_id, self.alexandria)

    # ------------------------------------------------------------------
    # Estimated cost by category
    # ------------------------------------------------------------------
    def test_one_estimate_line_per_category_on_create(self):
        shipment = self._create_shipment()
        categories = shipment.estimate_line_ids.mapped('category')
        self.assertEqual(len(categories), 7)
        self.assertEqual(len(set(categories)), 7)
        self.assertAlmostEqual(shipment.estimated_cost, 0.0, 2)

    def test_estimate_total_is_the_sum_of_the_lines(self):
        shipment = self._create_shipment()
        self._set_estimate(shipment, 'freight', 1500.0)
        self._set_estimate(shipment, 'customs', 700.0)
        self._set_estimate(shipment, 'bank', 80.0)
        self.assertAlmostEqual(shipment.estimated_cost, 2280.0, 2)

    def test_estimate_line_is_unique_per_category(self):
        shipment = self._create_shipment()
        with self.assertRaises(IntegrityError):
            with self.env.cr.savepoint():
                self.Estimate.create({
                    'shipment_id': shipment.id,
                    'category': 'freight',
                })

    def test_category_comparison(self):
        shipment = self._create_shipment()
        self._set_estimate(shipment, 'freight', 1500.0)
        self._set_estimate(shipment, 'customs', 700.0)
        self.env['exp.out.shipment.cost'].create([
            {'shipment_id': shipment.id, 'name': 'Ocean freight', 'category': 'freight', 'amount': 1800.0},
            {'shipment_id': shipment.id, 'name': 'Customs broker', 'category': 'customs', 'amount': 500.0},
            {'shipment_id': shipment.id, 'name': 'Truck', 'category': 'inland', 'amount': 200.0},
        ])
        rows = {row['code']: row for row in shipment._get_category_comparison()}
        self.assertAlmostEqual(rows['freight']['estimated'], 1500.0, 2)
        self.assertAlmostEqual(rows['freight']['actual'], 1800.0, 2)
        self.assertAlmostEqual(rows['freight']['variance'], -300.0, 2)
        self.assertAlmostEqual(rows['freight']['variance_pct'], -20.0, 2)
        self.assertAlmostEqual(rows['customs']['variance'], 200.0, 2)
        # a category with an actual cost and no estimate still shows up
        self.assertAlmostEqual(rows['inland']['actual'], 200.0, 2)
        self.assertAlmostEqual(rows['inland']['variance'], -200.0, 2)
        # categories with neither an estimate nor a cost are left out
        self.assertNotIn('bank', rows)

    def test_estimate_line_shows_actual_and_variance(self):
        shipment = self._create_shipment()
        line = self._set_estimate(shipment, 'freight', 1000.0)
        self.env['exp.out.shipment.cost'].create({
            'shipment_id': shipment.id, 'name': 'Freight', 'category': 'freight', 'amount': 1250.0,
        })
        self.assertAlmostEqual(line.actual_amount, 1250.0, 2)
        self.assertAlmostEqual(line.variance_amount, -250.0, 2)
        self.assertAlmostEqual(line.variance_pct, -25.0, 2)

    def test_missing_categories_can_be_added_back(self):
        shipment = self._create_shipment()
        shipment.estimate_line_ids.filtered(lambda l: l.category == 'bank').unlink()
        self.assertEqual(len(shipment.estimate_line_ids), 6)
        shipment.action_add_missing_categories()
        self.assertEqual(len(shipment.estimate_line_ids), 7)

    def test_foreign_currency_estimate_is_converted(self):
        eur = self.env.ref('base.EUR')
        eur.active = True
        self.env['res.currency.rate'].create({
            'name': fields.Date.today(),
            'rate': 0.5,
            'currency_id': eur.id,
            'company_id': self.company.id,
        })
        shipment = self._create_shipment()
        line = self._set_estimate(shipment, 'freight', 100.0, currency=eur)
        line.date = fields.Date.today()
        self.assertAlmostEqual(line.amount_company_currency, 200.0, 2)
        self.assertAlmostEqual(shipment.estimated_cost, 200.0, 2)

    # ------------------------------------------------------------------
    # Costs
    # ------------------------------------------------------------------
    def test_actual_cost_rolls_up(self):
        shipment = self._create_shipment()
        self._set_estimate(shipment, 'freight', 2000.0)
        self._set_estimate(shipment, 'customs', 500.0)
        self.env['exp.out.shipment.cost'].create([
            {'shipment_id': shipment.id, 'name': 'Ocean freight', 'category': 'freight', 'amount': 1500.0},
            {'shipment_id': shipment.id, 'name': 'Customs broker', 'category': 'customs', 'amount': 500.0},
        ])
        self.assertAlmostEqual(shipment.actual_cost, 2000.0, 2)
        self.assertAlmostEqual(shipment.actual_profit, 8000.0, 2)
        self.assertAlmostEqual(shipment.margin_pct, 80.0, 2)
        self.assertAlmostEqual(shipment.variance_amount, 500.0, 2)
        self.assertAlmostEqual(shipment.variance_pct, 20.0, 2)
        self.assertEqual(shipment.cost_line_count, 2)

    def test_loss_making_shipment(self):
        shipment = self._create_shipment()
        self.env['exp.out.shipment.cost'].create({
            'shipment_id': shipment.id, 'name': 'Emergency air freight',
            'category': 'freight', 'amount': 12000.0,
        })
        self.assertLess(shipment.actual_profit, 0)
        self.assertAlmostEqual(shipment.actual_profit, -2000.0, 2)
        self.assertAlmostEqual(shipment.margin_pct, -20.0, 2)

    def test_foreign_currency_cost_is_converted(self):
        eur = self.env.ref('base.EUR')
        eur.active = True
        self.env['res.currency.rate'].create({
            'name': fields.Date.today(),
            'rate': 0.5,
            'currency_id': eur.id,
            'company_id': self.company.id,
        })
        shipment = self._create_shipment()
        line = self.env['exp.out.shipment.cost'].create({
            'shipment_id': shipment.id,
            'name': 'Hapag-Lloyd invoice',
            'category': 'freight',
            'amount': 100.0,
            'currency_id': eur.id,
            'date': fields.Date.today(),
        })
        # 1 company currency unit = 0.5 EUR, so 100 EUR = 200 company currency units
        self.assertAlmostEqual(line.amount_company_currency, 200.0, 2)
        self.assertAlmostEqual(shipment.actual_cost, 200.0, 2)

    def test_cost_by_category_groups_amounts(self):
        shipment = self._create_shipment()
        self.env['exp.out.shipment.cost'].create([
            {'shipment_id': shipment.id, 'name': 'Freight 1', 'category': 'freight', 'amount': 1000.0},
            {'shipment_id': shipment.id, 'name': 'Freight 2', 'category': 'freight', 'amount': 500.0},
            {'shipment_id': shipment.id, 'name': 'Bank', 'category': 'bank', 'amount': 100.0},
        ])
        rows = {row['code']: row for row in shipment._get_cost_by_category()}
        self.assertAlmostEqual(rows['freight']['amount'], 1500.0, 2)
        self.assertAlmostEqual(rows['bank']['amount'], 100.0, 2)
        self.assertEqual(rows['freight']['label'], 'Freight')

    # ------------------------------------------------------------------
    # Validation and status flow
    # ------------------------------------------------------------------
    def test_arrival_before_departure_is_refused(self):
        with self.assertRaises(ValidationError):
            self._create_shipment(
                planned_departure_date='2026-03-10',
                planned_arrival_date='2026-03-01',
            )

    def test_status_flow(self):
        shipment = self._create_shipment()
        shipment.action_book()
        self.assertEqual(shipment.status, 'booked')
        shipment.action_start_transit()
        self.assertEqual(shipment.status, 'in_transit')
        shipment.action_mark_delivered()
        self.assertEqual(shipment.status, 'delivered')
        with self.assertRaises(UserError):
            shipment.action_cancel()

    def test_cannot_start_transit_from_draft(self):
        shipment = self._create_shipment()
        with self.assertRaises(UserError):
            shipment.action_start_transit()

    # ------------------------------------------------------------------
    # Multi-company
    # ------------------------------------------------------------------
    def test_multi_company_rule(self):
        other_company = self.env['res.company'].create({'name': 'Alexandria Branch'})
        other_partner = self.env['res.partner'].create({'name': 'Other Customer'})
        other_order = self.env['sale.order'].create({
            'partner_id': other_partner.id,
            'company_id': other_company.id,
            'order_line': [(0, 0, {'product_id': self.product.id, 'product_uom_qty': 1.0, 'price_unit': 500.0})],
        })
        other_shipment = self.Shipment.create({
            'sale_order_id': other_order.id,
            'company_id': other_company.id,
        })
        self.assertEqual(other_shipment.company_id, other_company)
        self.assertTrue(other_shipment.estimate_line_ids)

        user = self.env['res.users'].create({
            'name': 'Export User',
            'login': 'exp_out_test_user',
            'email': 'exp_out_test_user@example.com',
            'company_id': self.company.id,
            'company_ids': [(6, 0, [self.company.id])],
            'group_ids': [(6, 0, [self.env.ref('exp_out.group_exp_out_user').id])],
        })
        visible = self.Shipment.with_user(user).search([])
        self.assertNotIn(other_shipment, visible)

    def test_sale_order_smart_button(self):
        self._create_shipment()
        self.assertEqual(self.order.export_shipment_count, 1)
        action = self.order.action_view_export_shipments()
        self.assertEqual(action['res_model'], 'exp.out.shipment')
        self.assertEqual(action['domain'], [('sale_order_id', '=', self.order.id)])
