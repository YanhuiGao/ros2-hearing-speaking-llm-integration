from setuptools import find_packages, setup

package_name = 'hearing'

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
    description='ROS 2 audio recording, speech recognition, and intelligent response generation',
    license='LicenseRef-Undetermined',
    extras_require={
        'test': [
            'pytest',
        ],
    },
    entry_points={
        'console_scripts': [
            'recording_publisher = hearing.recording_publisher:main',
            'words_publisher = hearing.words_publisher:main',
            'response_node = hearing.response_node:main',
            'conversation_controller = hearing.conversation_controller:main',
            'voice_motion = hearing.voice_motion:main',
        ],
    },
)
