"""
Regression tests: one for each problem that was found and fixed after
version 1.0, so that it cannot come back unnoticed.

Run from the project folder:   python -m unittest -v
"""

import contextlib
import io
import os
import sys
import tempfile
import unittest
from datetime import date
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import main                                                       # noqa: E402
from ersms import analytics, config, data_io, database, services  # noqa: E402

TODAY = date(2026, 12, 11)
HEADER = "job_ref,customer_name,phone,device_type,issue,received_date,status,technician_id\n"


class TestFixes(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.conn = self.new_db("test.db")

    def tearDown(self):
        self.conn.close()
        self.tmp.cleanup()

    def path(self, name):
        return os.path.join(self.tmp.name, name)

    def new_db(self, name):
        conn = database.get_connection(self.path(name))
        database.init_db(conn)
        database.load_technicians(conn)
        return conn

    def import_text(self, *rows):
        with open(self.path("jobs.csv"), "w", encoding="utf-8") as f:
            f.write(HEADER + "\n".join(rows) + "\n")
        return services.import_jobs_from_csv(self.conn, self.path("jobs.csv"), today=TODAY)

    def test_sample_import_is_the_same_in_later_years(self):
        summary = services.import_jobs_from_csv(self.conn, config.SAMPLE_JOBS_CSV,
                                                today=date(2030, 1, 1))
        self.assertEqual((summary["imported"], len(summary["rejected"])), (86, 9))

    def test_demo_gives_the_documented_results(self):
        with mock.patch.object(config, "OUTPUT_DIR", self.path("out")), \
                contextlib.redirect_stdout(io.StringIO()), \
                mock.patch.object(main.analytics, "make_charts", return_value=[]), \
                mock.patch.object(main.services, "save_invoice", return_value=("", [])):
            main.run_demo(self.conn)
        jobs = database.list_jobs(self.conn)
        stats = analytics.compute_statistics(jobs)
        self.assertEqual(jobs[-1]["received_date"], "2026-12-11")
        self.assertEqual(jobs[-1]["expected_date"], "2026-12-14")
        self.assertAlmostEqual(jobs[-1]["total_amount"], 8305.26, places=2)
        self.assertAlmostEqual(stats["total_revenue"], 301943.31, places=2)
        self.assertAlmostEqual(stats["trend_slope"], 1.54, places=2)

    def test_new_job_skips_a_reference_already_imported(self):
        self.import_text("JOB0002,Ravi Kumar,9830011223,Mobile,Cracked screen,2026-12-01,,")
        job_id, _, _ = services.register_job(self.conn, 1, "Mobile", "Vivo", None,
                                             "Broken speaker", today=TODAY)
        self.assertEqual(database.get_job(self.conn, job_id)["job_ref"], "JOB0003")
        self.assertFalse(self.conn.in_transaction)

    def test_invoice_shows_the_billed_amount_after_a_rate_change(self):
        self.import_text("A1,Ravi Kumar,9830011223,Mobile,Cracked screen,2026-12-01,Ready,1")
        _, lines = services.save_invoice(self.conn, 1, self.tmp.name)
        self.assertNotIn("ALREADY BILLED", "\n".join(lines))
        with mock.patch.object(config, "GST_RATE", 0.12):
            _, lines = services.save_invoice(self.conn, 1, self.tmp.name)
        text = "\n".join(lines)
        self.assertIn("ALREADY BILLED", text)
        self.assertIn("234.82", text)                    # 199 + 18 % GST

    def test_exported_file_can_be_imported_again(self):
        services.import_jobs_from_csv(self.conn, config.SAMPLE_JOBS_CSV, today=TODAY)
        data_io.export_jobs(database.list_jobs(self.conn), self.path("export.csv"),
                            database.all_parts_totals(self.conn))
        copy = self.new_db("copy.db")
        try:
            summary = services.import_jobs_from_csv(copy, self.path("export.csv"), today=TODAY)
            self.assertEqual((summary["imported"], len(summary["rejected"])), (86, 0))
            columns = ("job_ref", "customer_phone", "device_type", "priority", "status",
                       "technician_name", "received_date", "expected_date",
                       "delivered_date", "under_warranty", "total_amount")
            old, new = ([tuple(j[c] for c in columns) for j in database.list_jobs(c_)]
                        for c_ in (self.conn, copy))
            self.assertEqual(old, new)
        finally:
            copy.close()

    def test_import_checks_the_technician(self):
        # technician 1 repairs mobiles and tablets only; 999 does not exist
        summary = self.import_text(
            "A1,Ravi Kumar,9830011223,Laptop,Will not boot,2026-12-01,Received,1",
            "A2,Ravi Kumar,9830011223,Mobile,Cracked screen,2026-12-01,Received,999",
            "A3,Ravi Kumar,9830011223,Mobile,Cracked screen,2026-12-01,Received,1",
            "A4,Ravi Kumar,9830011223,Laptop,Will not boot,2026-12-01,Cancelled,1",
            "A5,Ravi Kumar,9830011223,Laptop,Will not boot,2026-12-01,Ready,1")
        jobs = {j["job_ref"]: j["technician_name"] for j in database.list_jobs(self.conn)}
        self.assertEqual(jobs["A1"], "Priya Sen")
        self.assertIsNotNone(jobs["A2"])
        self.assertEqual(jobs["A3"], "Rahul Das")
        self.assertEqual(jobs["A4"], "Rahul Das")        # finished: history is kept
        self.assertEqual(jobs["A5"], "Rahul Das")
        self.assertEqual(summary["filled"]["technician_id (unknown or without the skill)"], 2)


if __name__ == "__main__":
    unittest.main()
