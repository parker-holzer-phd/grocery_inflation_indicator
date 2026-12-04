"""Execute the exploration notebook using this Python interpreter and save outputs."""

import argparse
import json
import os
from pathlib import Path
import sys
import tempfile

import nbformat
from nbclient import NotebookClient
from jupyter_client import KernelManager
from jupyter_client.kernelspec import KernelSpecManager


def main():
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--notebook", type=Path, default=root / "data_exploration.ipynb")
    args = parser.parse_args()
    notebook = nbformat.read(args.notebook, as_version=4)
    nbformat.validate(notebook)
    # Avoid registering a kernel or writing configuration into the user's home.
    with tempfile.TemporaryDirectory(prefix="food-exploration-kernel-") as temporary:
        temporary = Path(temporary)
        kernel_dir = temporary / "kernels" / "food-exploration"
        kernel_dir.mkdir(parents=True)
        (kernel_dir / "kernel.json").write_text(json.dumps({
            "argv": [sys.executable, "-m", "ipykernel_launcher", "-f", "{connection_file}"],
            "display_name": "FoodExploration virtual environment", "language": "python",
        }))
        manager = KernelManager(
            kernel_name="food-exploration",
            kernel_spec_manager=KernelSpecManager(kernel_dirs=[str(kernel_dir.parent)]),
            connection_file=str(temporary / "connection.json"),
        )
        client = NotebookClient(
            notebook, km=manager, timeout=180,
            resources={"metadata": {"path": str(root)}},
        )
        environment = dict(os.environ)
        environment.update({"MPLCONFIGDIR": str(temporary / "matplotlib"),
                            "IPYTHONDIR": str(temporary / "ipython"),
                            "JUPYTER_RUNTIME_DIR": str(temporary / "runtime")})
        # A supplied KernelManager remains caller-owned, including shutdown.
        try:
            client.execute(env=environment)
        finally:
            if manager.has_kernel:
                manager.shutdown_kernel(now=True)
    nbformat.validate(notebook)
    nbformat.write(notebook, args.notebook)
    code_cells = [cell for cell in notebook.cells if cell.cell_type == "code"]
    print(f"Executed {len(code_cells)} code cells successfully: {args.notebook}")


if __name__ == "__main__":
    main()
