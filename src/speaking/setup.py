from setuptools import find_packages, setup

package_name = 'speaking'

setup(
    name=package_name,
    version='0.0.0',
    packages=find_packages(exclude=['test']),
    data_files=[
        ('share/ament_index/resource_index/packages',
            ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='Yanhui Gao',
    maintainer_email='97811848+YanhuiGao@users.noreply.github.com',
    description='ROS 2 speech synthesis and audio playback services',
    license='LicenseRef-Undetermined',
    extras_require={
        'test': [
            'pytest',
        ],
    },
    entry_points={
        'console_scripts': [
            "speak = speaking.speak:main",
            "speak_client = speaking.speak_client:main",
        ],
    },
)
