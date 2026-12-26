from glob import glob

from setuptools import setup

package_name = "scara_ros"

setup(
    name=package_name,
    version="0.1.0",
    # Symulator protokolu i SerialTransport biora sie wprost z webapp/backend,
    # zeby w repo byla jedna implementacja protokolu po stronie PC.
    packages=[package_name, f"{package_name}.sim_backend"],
    package_dir={f"{package_name}.sim_backend": "../../webapp/backend"},
    data_files=[
        ("share/ament_index/resource_index/packages", [f"resource/{package_name}"]),
        (f"share/{package_name}", ["package.xml"]),
        (f"share/{package_name}/launch", glob("launch/*.launch.py")),
        (f"share/{package_name}/urdf", ["../../sim/scara.urdf", "../../sim/scara_chwytak.urdf"]),
        # sim_backend/geometry.py czyta stad geometrie po instalacji
        (f"share/{package_name}/config", ["../../config/geometria_robota.yaml"]),
    ],
    install_requires=["setuptools"],
    extras_require={"test": ["pytest"]},
    zip_safe=True,
    maintainer="WeaverTech",
    maintainer_email="noreply@users.noreply.github.com",
    description="ROS 2 driver for the SCARA arm (SCARA-FW 2.6 serial protocol)",
    license="MIT",
    entry_points={
        "console_scripts": [
            "scara_driver = scara_ros.driver:main",
            "demo_square = scara_ros.demo_square:main",
        ],
    },
)
