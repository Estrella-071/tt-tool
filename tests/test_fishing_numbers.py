import unittest
from pathlib import Path
import cv2
import numpy as np
from fisher.phone_runtime import FishingNumberReader


class FishingNumberReaderTests(unittest.TestCase):
    def test_reads_real_rod_balance(self):
        reader = FishingNumberReader()
        assets = Path(__file__).parent / 'assets'
        rods = cv2.imread(str(assets / 'fishing_rods_sample.png'))
        self.assertEqual(reader.rods(rods), 4643)
        self.assertIsNone(reader.rods(np.zeros_like(rods)))


if __name__ == '__main__':
    unittest.main()
