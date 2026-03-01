import unittest

from app import detect_recurring_charges, detect_spend_spikes


class InsightsDetectionTests(unittest.TestCase):
    def test_detect_recurring_charges_flags_subscription_like_pattern(self):
        txs = [
            {"date": "2025-01-05", "description": "NETFLIX", "amount": -15.99, "merchant": "NETFLIX", "category": "Subscriptions"},
            {"date": "2025-02-05", "description": "NETFLIX", "amount": -15.49, "merchant": "NETFLIX", "category": "Subscriptions"},
            {"date": "2025-03-05", "description": "NETFLIX", "amount": -16.10, "merchant": "NETFLIX", "category": "Subscriptions"},
            {"date": "2025-03-10", "description": "Coffee", "amount": -5.00, "merchant": "CAFE", "category": "Dining"},
        ]

        recurring = detect_recurring_charges(txs)

        self.assertEqual(len(recurring), 1)
        self.assertEqual(recurring[0]["merchant"], "NETFLIX")
        self.assertEqual(recurring[0]["label"], "possible subscription")
        self.assertEqual(len(recurring[0]["months"]), 3)

    def test_detect_spend_spikes_flags_category_outlier_vs_trailing_window(self):
        txs = [
            {"date": "2024-01-10", "amount": -100.0, "category": "Dining", "description": "Dine1"},
            {"date": "2024-02-10", "amount": -105.0, "category": "Dining", "description": "Dine2"},
            {"date": "2024-03-10", "amount": -95.0, "category": "Dining", "description": "Dine3"},
            {"date": "2024-04-10", "amount": -102.0, "category": "Dining", "description": "Dine4"},
            {"date": "2024-05-10", "amount": -98.0, "category": "Dining", "description": "Dine5"},
            {"date": "2024-06-10", "amount": -101.0, "category": "Dining", "description": "Dine6"},
            {"date": "2024-07-10", "amount": -260.0, "category": "Dining", "description": "Dine spike"},
        ]

        spikes = detect_spend_spikes(txs)

        self.assertEqual(len(spikes), 1)
        self.assertEqual(spikes[0]["category"], "Dining")
        self.assertEqual(spikes[0]["month"], "2024-07")
        self.assertGreater(spikes[0]["amount"], spikes[0]["trailing_mean"])


if __name__ == "__main__":
    unittest.main()
