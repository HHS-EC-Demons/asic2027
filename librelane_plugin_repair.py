"""
LibreLane plugin: repair slow edges without a buffer on every small net.

The cell library limits each output to 8 loads, so a normal repair adds
thousands of buffers, and wires to them fill Metal3. This step gives repair a
copy of the library with a higher limit. Its limits on edges and load stay.
"""
import os
import re

from librelane.config import Variable
from librelane.steps import OpenROAD, Step


@Step.factory.register()
class RepairDesign(OpenROAD.RepairDesignPostGPL):
    id = "Project.RepairDesign"
    name = "Repair Design With More Loads per Net"

    config_vars = OpenROAD.RepairDesignPostGPL.config_vars + [
        Variable("REPAIR_MAX_FANOUT", int, "Most loads on one net before it gets buffers.", default=32),
    ]

    def run(self, state_in, **kwargs):
        limit = f"default_max_fanout : {self.config['REPAIR_MAX_FANOUT']};"
        libs = {}
        for corner, paths in self.config["CELL_LIBS"].items():
            libs[corner] = []
            for path in paths:
                text, found = re.subn(r"default_max_fanout\s*:\s*[\d.]+\s*;", limit, open(path).read())
                if not found:
                    raise ValueError(f"no fanout limit in {path}")
                copy = os.path.join(self.step_dir, os.path.basename(path))
                with open(copy, "w") as f:
                    f.write(text)
                libs[corner].append(type(path)(copy))
        self.config = self.config.copy(CELL_LIBS=libs)
        return super().run(state_in, **kwargs)
