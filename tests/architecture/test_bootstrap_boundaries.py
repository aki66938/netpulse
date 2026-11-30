import inspect
import unittest

import src.main as main_module


class BootstrapBoundaryTests(unittest.TestCase):
    def test_main_module_only_exposes_bootstrap_entrypoints(self):
        source = inspect.getsource(main_module)

        self.assertNotIn("def collect_device_data", source)
        self.assertNotIn("def on_config_change", source)
        self.assertNotIn("def signal_handler", source)
        self.assertNotIn("ThreadPoolExecutor", source)
        self.assertIn("def main()", source)


if __name__ == "__main__":
    unittest.main()
