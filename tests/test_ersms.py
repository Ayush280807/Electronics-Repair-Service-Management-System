"""
Automated tests for ERSMS (normal, invalid and boundary inputs).

Run from the project folder:   python -m unittest -v
Each test uses a temporary database, so real data is never touched.
"""

import os
import sys
import tempfile
import unittest
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ersms import (analytics, billing, config, data_io, database,  # noqa: E402
                   scheduler, services, validation)


class TestValidation(unittest.TestCase):
    def test_phone_normal_formats(self):
        self.assertEqual(validation.validate_phone("9830012345"), "9830012345")
        self.assertEqual(validation.validate_phone("+91 98300 12345"), "9830012345")
        self.assertEqual(validation.validate_phone("09830012345"), "9830012345")

    def test_phone_invalid(self):
        for bad in ("12345", "98300123456", "5830012345", "98300abcde", ""):
            with self.assertRaises(ValueError):
                validation.validate_phone(bad)

    def test_name_boundaries(self):
        self.assertEqual(validation.validate_name("al"), "Al")           # 2 chars: lowest valid
        self.assertEqual(len(validation.validate_name("a" * 50)), 50)    # 50 chars: highest valid
        for bad in ("A", "a" * 51, "R2D2", "  "):
            with self.assertRaises(ValueError):
                validation.validate_name(bad)

    def test_device_aliases(self):
        self.assertEqual(validation.validate_device_type("  tv "), "Television")
        self.assertEqual(validation.validate_device_type("LAPTOP"), "Laptop")
        self.assertEqual(validation.validate_device_type("1"), "Mobile")
        with self.assertRaises(ValueError):
            validation.validate_device_type("Washing Machine")

    def test_number_range(self):
        self.assertEqual(validation.validate_number("0", 0, 40), 0.0)
        self.assertEqual(validation.validate_number("40", 0, 40), 40.0)
        for bad in ("-0.1", "40.1", "abc", "nan"):
            with self.assertRaises(ValueError):
                validation.validate_number(bad, 0, 40)

    def test_dates(self):
        today = date(2026, 12, 11)
        self.assertEqual(validation.validate_date("11/12/2026", today=today), "2026-12-11")
        self.assertEqual(validation.validate_date("2026-12-11", today=today), "2026-12-11")
        with self.assertRaises(ValueError):
            validation.validate_date("2026-12-12", today=today)          # future
        with self.assertRaises(ValueError):
            validation.validate_date("31/02/2026", today=today)          # impossible


class TestBilling(unittest.TestCase):
    def test_normal_bill(self):
        # 199 + 1500 + 1.5*300 = 2149; -10% = 1934.10; +18% GST = 2282.24
        bill = billing.calculate_bill("Mobile", 1.5, [1], [1500], "Normal", False, 10)
        self.assertAlmostEqual(bill["grand_total"], 2282.24, places=2)

    def test_urgent_bill(self):
        # 199 + 4850 + 2.5*450 = 6174; +20% = 7408.80; -5% = 7038.36; +18% = 8305.26
        bill = billing.calculate_bill("Laptop", 2.5, [1, 1], [4200, 650], "Urgent", False, 5)
        self.assertAlmostEqual(bill["surcharge"], 1234.80, places=2)
        self.assertAlmostEqual(bill["grand_total"], 8305.26, places=2)

    def test_warranty_makes_labour_free(self):
        bill = billing.calculate_bill("Laptop", 3, [1], [2000], "Normal", True, 0)
        self.assertEqual(bill["labour_charge"], 0)
        self.assertAlmostEqual(bill["grand_total"], (199 + 2000) * 1.18, places=2)

    def test_minimum_bill(self):
        bill = billing.calculate_bill("Printer", 0, [], [])
        self.assertAlmostEqual(bill["grand_total"], 234.82, places=2)    # 199 * 1.18

    def test_discount_boundary(self):
        billing.calculate_bill("Mobile", 1, [], [], discount_percent=30)  # allowed
        with self.assertRaises(ValueError):
            billing.calculate_bill("Mobile", 1, [], [], discount_percent=30.01)

    def test_invalid_parts(self):
        with self.assertRaises(ValueError):
            billing.parts_total([1, 2], [100])                            # length mismatch
        with self.assertRaises(ValueError):
            billing.parts_total([1], [-5])                                # negative price
        self.assertEqual(billing.parts_total([2, 3], [100, 50]), 350.0)


class TestScheduler(unittest.TestCase):
    TECHS = [
        {"technician_id": 1, "name": "A", "skills": "Mobile,Tablet", "experience_years": 6},
        {"technician_id": 2, "name": "B", "skills": "Laptop", "experience_years": 8},
        {"technician_id": 4, "name": "D", "skills": "Mobile,Laptop", "experience_years": 3},
    ]

    def test_status_flow(self):
        self.assertTrue(scheduler.can_change_status("Received", "Diagnosing"))
        self.assertFalse(scheduler.can_change_status("Received", "Delivered"))
        self.assertFalse(scheduler.can_change_status("Delivered", "Repairing"))

    def test_assign_least_workload(self):
        tech = scheduler.assign_technician("Mobile", self.TECHS, {1: 2, 4: 0})
        self.assertEqual(tech["technician_id"], 4)

    def test_assign_tie_uses_experience(self):
        tech = scheduler.assign_technician("Mobile", self.TECHS, {1: 1, 4: 1})
        self.assertEqual(tech["technician_id"], 1)                        # 6 yrs > 3 yrs

    def test_assign_none_when_full(self):
        full = config.MAX_JOBS_PER_TECHNICIAN
        self.assertIsNone(scheduler.assign_technician("Mobile", self.TECHS, {1: full, 4: full}))
        self.assertIsNone(scheduler.assign_technician("Printer", self.TECHS, {}))

    def test_completion_skips_sunday(self):
        # 2026-12-11 is a Friday; 4 working days: Sat 12, Mon 14, Tue 15, Wed 16
        self.assertEqual(scheduler.estimate_completion("2026-12-11", "Laptop", "Normal"),
                         "2026-12-16")
        # Urgent halves 4 -> 2 days: Sat 12, Mon 14
        self.assertEqual(scheduler.estimate_completion("2026-12-11", "Laptop", "Urgent"),
                         "2026-12-14")

    def test_priority_queue_order(self):
        jobs = [
            {"job_id": 1, "status": "Received", "priority": "Low", "received_date": "2026-12-01"},
            {"job_id": 2, "status": "Received", "priority": "Urgent", "received_date": "2026-12-10"},
            {"job_id": 3, "status": "Delivered", "priority": "Urgent", "received_date": "2026-12-01"},
            {"job_id": 4, "status": "Repairing", "priority": "Normal", "received_date": "2026-12-09"},
        ]
        order = scheduler.priority_queue(jobs, date(2026, 12, 11))
        # scores: job1 = 10+10 = 20, job2 = 30+1 = 31, job4 = 20+2 = 22; job3 is closed
        self.assertEqual([j["job_id"] for _, j in order], [2, 4, 1])
        self.assertEqual([s for s, _ in order], [31, 22, 20])


class TestAnalytics(unittest.TestCase):
    def test_statistics(self):
        jobs = []
        for i, (rec, dlv) in enumerate([("2026-10-01", "2026-10-03"),
                                        ("2026-10-05", "2026-10-09"),
                                        ("2026-11-01", "2026-11-07")]):
            jobs.append({"job_id": i, "device_type": "Mobile", "status": "Delivered",
                         "received_date": rec, "delivered_date": dlv,
                         "total_amount": 1000.0, "technician_name": "A"})
        stats = analytics.compute_statistics(jobs)
        self.assertAlmostEqual(stats["tat_mean"], 4.0)                  # (2+4+6)/3
        self.assertAlmostEqual(stats["tat_median"], 4.0)
        self.assertAlmostEqual(stats["tat_std"], 1.63299, places=4)      # population std
        self.assertAlmostEqual(stats["total_revenue"], 3000.0)
        self.assertEqual(int(stats["status_matrix"][0, 4]), 3)           # Mobile x Delivered

    def test_trend(self):
        jobs = []
        for month, n in (("2026-07", 10), ("2026-08", 12), ("2026-09", 14),
                         ("2026-10", 16), ("2026-11", 5)):
            for k in range(n):
                jobs.append({"job_id": len(jobs), "device_type": "Laptop",
                             "status": "Received", "received_date": f"{month}-0{k % 9 + 1}",
                             "delivered_date": None, "total_amount": None,
                             "technician_name": None})
        stats = analytics.compute_statistics(jobs)
        self.assertAlmostEqual(stats["trend_slope"], 2.0)                # +2 jobs per month
        self.assertAlmostEqual(stats["forecast"], 18.0)                  # month 5 estimate


class TestDatabaseAndServices(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.conn = database.get_connection(os.path.join(self.tmp.name, "test.db"))
        database.init_db(self.conn)
        database.load_technicians(self.conn)

    def tearDown(self):
        self.conn.close()
        self.tmp.cleanup()

    def test_duplicate_customer_refused(self):
        database.add_customer(self.conn, "Ravi Kumar", "9830011223")
        with self.assertRaises(ValueError):
            database.add_customer(self.conn, "Someone Else", "9830011223")

    def test_full_job_lifecycle(self):
        cid = database.add_customer(self.conn, "Ravi Kumar", "9830011223")
        job_id, tech, _ = services.register_job(self.conn, cid, "Mobile", "Xiaomi",
                                                None, "Cracked screen")
        self.assertIsNotNone(tech)
        services.add_part_to_job(self.conn, job_id, "Display", 1, 1500)
        services.set_labour_and_discount(self.conn, job_id, 1.5, 10)
        with self.assertRaises(ValueError):                              # skips steps
            services.change_status(self.conn, job_id, "Delivered")
        for status in ("Diagnosing", "Repairing", "Ready"):
            services.change_status(self.conn, job_id, status)
        job = database.get_job(self.conn, job_id)
        self.assertAlmostEqual(job["total_amount"], 2282.24, places=2)
        with self.assertRaises(ValueError):                              # bill is locked
            services.add_part_to_job(self.conn, job_id, "Glue", 1, 10)
        self.assertEqual(len(database.get_status_history(self.conn, job_id)), 4)

    def test_sample_csv_import(self):
        summary = services.import_jobs_from_csv(self.conn, config.SAMPLE_JOBS_CSV,
                                                today=date(2026, 12, 11))
        self.assertEqual(summary["read"], 95)
        self.assertEqual(summary["imported"], 86)
        self.assertEqual(len(summary["rejected"]), 9)
        # importing the same file again must not create duplicates
        again = services.import_jobs_from_csv(self.conn, config.SAMPLE_JOBS_CSV,
                                              today=date(2026, 12, 11))
        self.assertEqual(again["imported"], 0)

    def test_missing_file(self):
        with self.assertRaises(FileNotFoundError):
            data_io.read_and_clean_jobs("no_such_file.csv", date(2026, 12, 11))


if __name__ == "__main__":
    unittest.main()
