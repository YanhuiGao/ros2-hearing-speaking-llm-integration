
"""Unit tests for the ROS 2 speaking service."""

import math
import stat

from pathlib import Path
from tempfile import mkdtemp
from unittest.mock import Mock, patch

import pytest
import rclpy

from rclpy.parameter import Parameter
from rclpy.qos import (
    DurabilityPolicy,
    HistoryPolicy,
    ReliabilityPolicy,
)

from hearing_interfaces.srv import Speak

from speaking.audio_player import PlaybackResult
from speaking.errors import SpeakingError
from speaking.speak import SpeakingService
from speaking.speech_synthesizer import SynthesisResult


# ============================================================
# Fixtures and helpers
# ============================================================


@pytest.fixture
def ros_context():
    """Initialize and release the ROS context for each test."""

    rclpy.init(args=[])

    try:
        yield
    finally:
        if rclpy.ok():
            rclpy.shutdown()


@pytest.fixture
def node_factory(ros_context, tmp_path, monkeypatch):
    """Create service nodes with isolated audio directories."""

    nodes = []

    monkeypatch.setattr(
        "speaking.speak.shutil.which",
        lambda executable: f"/usr/bin/{executable}",
    )

    monkeypatch.setattr(
        "speaking.speak.Path.home",
        lambda: tmp_path,
    )

    def isolated_mkdtemp(prefix, dir=None):
        root = tmp_path if dir is None else dir

        return mkdtemp(
            prefix=prefix,
            dir=root,
        )

    monkeypatch.setattr(
        "speaking.speak.mkdtemp",
        isolated_mkdtemp,
    )

    def create(**overrides):
        defaults = dict(
            SpeakingService.PARAMETER_DEFAULTS
        )

        defaults.update(overrides)

        with patch.object(
            SpeakingService,
            "PARAMETER_DEFAULTS",
            defaults,
        ):
            node = SpeakingService()

        nodes.append(node)

        return node

    yield create

    for node in reversed(nodes):
        node.destroy_node()


@pytest.fixture
def node(node_factory):
    """Create a default speaking service."""

    return node_factory()


@pytest.fixture
def audio_backend(node):
    """Mock synthesis and playback using real temporary files."""

    paths = []
    operations = []

    def synthesize(text, output_path):
        output_path = Path(output_path)

        paths.append(output_path)
        operations.append("synthesis")

        output_path.write_bytes(b"mock audio")
        output_path.chmod(0o600)

        return SynthesisResult(
            file_path=output_path,
            text_length=len(text),
            synthesis_duration=0.1,
            file_size=10,
        )

    def play(file_path):
        operations.append("playback")

        assert file_path.is_file()

        return PlaybackResult(
            file_path=file_path,
            audio_duration=1.0,
            playback_duration=1.01,
            file_size=10,
        )

    with patch.object(
        node._synthesizer,
        "synthesize",
        side_effect=synthesize,
    ) as synthesis, patch.object(
        node._player,
        "play",
        side_effect=play,
    ) as playback:

        yield {
            "synthesis": synthesis,
            "playback": playback,
            "paths": paths,
            "operations": operations,
        }


def call_service(node, text):
    """Invoke the service callback with real ROS messages."""

    request = Speak.Request()
    request.words = text

    response = node.speak_callback(
        request,
        Speak.Response(),
    )

    return response.response


def assert_lock_released(node):
    """Verify that the request lock is available."""

    assert node._request_lock.acquire(blocking=False)

    node._request_lock.release()


def request_directories(root):
    """Find directories allocated by speaking requests."""

    return list(
        root.rglob("ros2_speech_*")
    )


def component_error(code, stage="synthesis"):
    """Construct a controlled component failure."""

    return SpeakingError(
        code,
        "Controlled test failure",
        stage,
    )


# ============================================================
# A. Initialization and configuration
# ============================================================


def test_default_initialization(node):
    assert node.get_name() == "speaking_service"
    assert node._is_ready()
    assert node._resource_safe
    assert not node._shutting_down
    assert node._retention_root is None

    assert node._synthesizer.is_ready
    assert node._player.is_ready

    assert_lock_released(node)


def test_default_parameters(node):
    expected = {
        "service_name": "speak",
        "tts_language": "en",
        "tts_domain": "com",
        "tts_slow": False,
        "tts_timeout": 30.0,
        "audio_backend": "alsa",
        "audio_device": "plughw:CARD=PCH,DEV=0",
        "playback_timeout": 60.0,
        "max_text_length": 1000,
        "retain_audio": False,
        "heartbeat_interval": 1.0,
        "log_text": False,
        "enable_metrics": True,
    }

    assert len(expected) == 13

    for name, value in expected.items():
        actual = node.get_parameter(name).value

        assert actual == value
        assert type(actual) is type(value)

        assert node.describe_parameter(
            name
        ).read_only


def test_read_only_parameter_update(node):
    parameter = Parameter(
        "max_text_length",
        value=500,
    )

    result = node.set_parameters_atomically(
        [parameter]
    )

    assert not result.successful
    assert node.max_text_length == 1000

    assert node.get_parameter(
        "max_text_length"
    ).value == 1000


def test_custom_configuration(node_factory):
    node = node_factory(
        service_name="custom_speak",
        tts_language="fr",
        tts_domain="co.uk",
        tts_slow=True,
        tts_timeout=10.0,
        playback_timeout=15.0,
        max_text_length=200,
        heartbeat_interval=0.5,
        log_text=True,
        enable_metrics=False,
    )

    assert node.service_name == "custom_speak"

    assert node._synthesizer.language == "fr"
    assert node._synthesizer.domain == "co.uk"
    assert node._synthesizer.slow is True
    assert node._synthesizer.timeout == 10.0
    assert node._synthesizer.max_text_length == 200

    assert node._player.timeout == 15.0

    assert node.heartbeat_interval == 0.5
    assert node.log_text is True
    assert node.enable_metrics is False

    assert node._is_ready()


@pytest.mark.parametrize(
    "name,value",
    [
        ("service_name", ""),
        ("service_name", " speak"),
        ("service_name", "/speak"),
        ("heartbeat_interval", 0.0),
        ("heartbeat_interval", -1.0),
        ("heartbeat_interval", math.inf),
        ("heartbeat_interval", math.nan),
        ("tts_language", "invalid_language"),
        ("tts_timeout", 0.0),
        ("playback_timeout", -1.0),
        ("max_text_length", 0),
        ("audio_backend", "unsupported"),
        ("audio_device", ""),
    ],
)
def test_invalid_startup_configuration(
    node_factory,
    name,
    value,
):
    with pytest.raises(SpeakingError) as error:
        node_factory(**{name: value})

    assert error.value.code == "INVALID_PARAMETER"


@pytest.mark.parametrize(
    "executable",
    ["ffprobe", "mpg123"],
)
def test_missing_executable(
    node_factory,
    monkeypatch,
    executable,
):
    def find_executable(name):
        if name == executable:
            return None

        return f"/usr/bin/{name}"

    monkeypatch.setattr(
        "speaking.speak.shutil.which",
        find_executable,
    )

    with pytest.raises(SpeakingError) as error:
        node_factory()

    assert error.value.code == "NOT_READY"
    assert error.value.stage == (
        "service_initialization"
    )


# ============================================================
# B. ROS interfaces and readiness
# ============================================================


def test_ros_interfaces(node):
    assert node.readiness_publisher is not None
    assert node.speak_service is not None
    assert node.heartbeat_timer is not None

    assert node.readiness_publisher.topic_name == (
        "/status/speaking_ready"
    )

    # Inspect services registered in the ROS graph.
    services = dict(
        node.get_service_names_and_types()
    )

    assert "/speak" in services

    assert "hearing_interfaces/srv/Speak" in (
        services["/speak"]
    )



def test_readiness_qos(node_factory):
    # Capture the configured QoS while creating a real publisher.
    from rclpy.node import Node

    configured_profiles = []

    original_create_publisher = Node.create_publisher

    def capture_publisher(
        self,
        msg_type,
        topic,
        qos_profile,
        *args,
        **kwargs,
    ):
        if topic == "status/speaking_ready":
            configured_profiles.append(qos_profile)

        return original_create_publisher(
            self,
            msg_type,
            topic,
            qos_profile,
            *args,
            **kwargs,
        )

    with patch.object(
        Node,
        "create_publisher",
        capture_publisher,
    ):
        node = node_factory()

    # Layer 1: Verify the configured QoS contract.
    assert len(configured_profiles) == 1

    configured_qos = configured_profiles[0]

    assert configured_qos.history == (
        HistoryPolicy.KEEP_LAST
    )

    assert configured_qos.depth == 1

    assert configured_qos.reliability == (
        ReliabilityPolicy.RELIABLE
    )

    assert configured_qos.durability == (
        DurabilityPolicy.TRANSIENT_LOCAL
    )

    # Layer 2: Verify the runtime publisher endpoint.
    endpoints = node.get_publishers_info_by_topic(
        "/status/speaking_ready"
    )

    matching_endpoints = [
        endpoint
        for endpoint in endpoints
        if (
            endpoint.node_name == node.get_name()
            and endpoint.node_namespace
            == node.get_namespace()
        )
    ]

    assert len(matching_endpoints) == 1

    runtime_qos = matching_endpoints[0].qos_profile

    assert runtime_qos.reliability == (
        ReliabilityPolicy.RELIABLE
    )

    assert runtime_qos.durability == (
        DurabilityPolicy.TRANSIENT_LOCAL
    )

    # History and depth may not be reported by the RMW.
    # Their configured values are verified above.
    if runtime_qos.history != HistoryPolicy.UNKNOWN:
        assert runtime_qos.history == (
            HistoryPolicy.KEEP_LAST
        )

        assert runtime_qos.depth == 1



def test_heartbeat_interval(node):
    assert node.heartbeat_timer.timer_period_ns == (
        1_000_000_000
    )


def test_readiness_publication(node):
    with patch.object(
        node,
        "readiness_publisher",
    ) as publisher:

        node.publish_readiness()

        publisher.publish.assert_called_once()

        message = publisher.publish.call_args.args[0]

        assert message.data is True


def test_readiness_independent_of_busy_state(node):
    assert node._request_lock.acquire(blocking=False)

    try:
        assert node._is_ready()
    finally:
        node._request_lock.release()


def test_unsafe_readiness_publication(node):
    node._mark_unsafe()

    with patch.object(
        node,
        "readiness_publisher",
    ) as publisher:

        node.publish_readiness()

        message = publisher.publish.call_args.args[0]

        assert message.data is False


# ============================================================
# C. Request validation
# ============================================================


@pytest.mark.parametrize(
    "text",
    ["", " ", "\t", "\n", " \t\n "],
)
def test_empty_text(
    node,
    audio_backend,
    tmp_path,
    text,
):
    assert call_service(
        node,
        text,
    ) == "ERROR_EMPTY_TEXT"

    audio_backend["synthesis"].assert_not_called()
    audio_backend["playback"].assert_not_called()

    assert request_directories(tmp_path) == []
    assert node._is_ready()

    assert_lock_released(node)


def test_excessive_text(
    node,
    audio_backend,
    tmp_path,
):
    assert call_service(
        node,
        "x" * 1001,
    ) == "ERROR_TEXT_TOO_LONG"

    audio_backend["synthesis"].assert_not_called()
    audio_backend["playback"].assert_not_called()

    assert request_directories(tmp_path) == []
    assert node._is_ready()


def test_maximum_text_length(node, audio_backend):
    assert call_service(
        node,
        "x" * 1000,
    ) == "OK"

    text = audio_backend[
        "synthesis"
    ].call_args.args[0]

    assert len(text) == 1000


def test_text_normalization(node, audio_backend):
    assert call_service(
        node,
        "  Hello robot. \n",
    ) == "OK"

    text = audio_backend[
        "synthesis"
    ].call_args.args[0]

    assert text == "Hello robot."


@pytest.mark.parametrize(
    "value",
    [None, 123, b"hello"],
)
def test_invalid_text_type(node, value):
    # ROS string fields reject these values before
    # the callback, so test the internal validator.

    with pytest.raises(SpeakingError) as error:
        node._validate_text(value)

    assert error.value.code == "INVALID_PARAMETER"


# ============================================================
# D. Successful request orchestration
# ============================================================


def test_successful_request(node, audio_backend):
    assert call_service(
        node,
        "Hello.",
    ) == "OK"

    audio_backend["synthesis"].assert_called_once()
    audio_backend["playback"].assert_called_once()

    assert node._is_ready()

    assert_lock_released(node)


def test_operation_order(node, audio_backend):
    assert call_service(
        node,
        "Hello.",
    ) == "OK"

    assert audio_backend["operations"] == [
        "synthesis",
        "playback",
    ]


def test_playback_receives_generated_path(
    node,
    audio_backend,
):
    assert call_service(
        node,
        "Hello.",
    ) == "OK"

    path = audio_backend["paths"][0]

    audio_backend["playback"].assert_called_once_with(
        path
    )


def test_successful_cleanup(node, audio_backend):
    assert call_service(
        node,
        "Hello.",
    ) == "OK"

    path = audio_backend["paths"][0]

    assert not path.exists()
    assert not path.parent.exists()


def test_repeated_request_isolation(
    node,
    audio_backend,
):
    for _ in range(3):
        assert call_service(
            node,
            "Hello.",
        ) == "OK"

    paths = audio_backend["paths"]

    assert len(paths) == 3
    assert len(set(paths)) == 3

    assert all(
        not path.parent.exists()
        for path in paths
    )

    assert node._is_ready()


def test_private_request_directory(
    node,
    audio_backend,
):
    original = audio_backend[
        "synthesis"
    ].side_effect

    def inspect_directory(text, output_path):
        directory = Path(output_path).parent

        assert stat.S_IMODE(
            directory.stat().st_mode
        ) == 0o700

        return original(text, output_path)

    audio_backend[
        "synthesis"
    ].side_effect = inspect_directory

    assert call_service(
        node,
        "Hello.",
    ) == "OK"


def test_response_after_cleanup(
    node,
    audio_backend,
):
    original = node._cleanup_request_directory

    def cleanup(directory):
        assert audio_backend["operations"] == [
            "synthesis",
            "playback",
        ]

        original(directory)

        assert not directory.exists()

    with patch.object(
        node,
        "_cleanup_request_directory",
        side_effect=cleanup,
    ) as mocked_cleanup:

        assert call_service(
            node,
            "Hello.",
        ) == "OK"

        mocked_cleanup.assert_called_once()


# ============================================================
# E. Error response mapping
# ============================================================


@pytest.mark.parametrize(
    "code",
    [
        "EMPTY_TEXT",
        "TEXT_TOO_LONG",
        "INVALID_PARAMETER",
        "TTS_FAILED",
        "INVALID_AUDIO",
        "PLAYBACK_FAILED",
        "PLAYBACK_TIMEOUT",
        "BUSY",
        "NOT_READY",
        "RESOURCE_NOT_SAFE",
        "SHUTTING_DOWN",
        "INTERNAL",
    ],
)
def test_known_error_mapping(code):
    error = component_error(code)

    assert SpeakingService._error_response(
        error
    ) == f"ERROR_{code}"


def test_unknown_error_mapping():
    error = component_error(
        "UNKNOWN_COMPONENT_ERROR"
    )

    assert SpeakingService._error_response(
        error
    ) == "ERROR_INTERNAL"


# ============================================================
# F. Recoverable failures
# ============================================================


def test_synthesis_failure(
    node,
    audio_backend,
    tmp_path,
):
    audio_backend[
        "synthesis"
    ].side_effect = component_error("TTS_FAILED")

    assert call_service(
        node,
        "Hello.",
    ) == "ERROR_TTS_FAILED"

    audio_backend["playback"].assert_not_called()

    assert request_directories(tmp_path) == []
    assert node._is_ready()

    assert_lock_released(node)


@pytest.mark.parametrize(
    "code",
    [
        "INVALID_AUDIO",
        "PLAYBACK_FAILED",
        "PLAYBACK_TIMEOUT",
    ],
)
def test_playback_failure(
    node,
    audio_backend,
    code,
):
    audio_backend[
        "playback"
    ].side_effect = component_error(
        code,
        "playback",
    )

    assert call_service(
        node,
        "Hello.",
    ) == f"ERROR_{code}"

    assert not audio_backend[
        "paths"
    ][0].parent.exists()

    assert node._is_ready()

    assert_lock_released(node)


def test_recovery_after_synthesis_failure(
    node,
    audio_backend,
):
    original = audio_backend[
        "synthesis"
    ].side_effect

    audio_backend[
        "synthesis"
    ].side_effect = component_error("TTS_FAILED")

    assert call_service(
        node,
        "Hello.",
    ) == "ERROR_TTS_FAILED"

    audio_backend[
        "synthesis"
    ].side_effect = original

    assert call_service(
        node,
        "Hello.",
    ) == "OK"

    assert node._is_ready()


def test_recovery_after_playback_timeout(
    node,
    audio_backend,
):
    original = audio_backend[
        "playback"
    ].side_effect

    audio_backend[
        "playback"
    ].side_effect = component_error(
        "PLAYBACK_TIMEOUT",
        "playback",
    )

    assert call_service(
        node,
        "Hello.",
    ) == "ERROR_PLAYBACK_TIMEOUT"

    audio_backend[
        "playback"
    ].side_effect = original

    assert call_service(
        node,
        "Hello.",
    ) == "OK"

    assert node._is_ready()


# ============================================================
# G. Retention and resource ownership
# ============================================================


def test_retention_directory_permissions(
    node_factory,
):
    node = node_factory(retain_audio=True)

    root = node._retention_root

    assert root.is_dir()

    assert stat.S_IMODE(
        root.stat().st_mode
    ) == 0o700


def test_insecure_retention_directory_rejected(
    node_factory,
    tmp_path,
):
    root = (
        tmp_path
        / ".local"
        / "state"
        / "ros2_hearing"
        / "speech"
    )

    root.mkdir(parents=True)
    root.chmod(0o755)

    with pytest.raises(SpeakingError) as error:
        node_factory(retain_audio=True)

    assert error.value.code == "INVALID_PARAMETER"


def test_symlink_retention_directory_rejected(
    node_factory,
    tmp_path,
):
    root = (
        tmp_path
        / ".local"
        / "state"
        / "ros2_hearing"
        / "speech"
    )

    root.parent.mkdir(parents=True)

    target = tmp_path / "other_directory"
    target.mkdir(mode=0o700)

    root.symlink_to(
        target,
        target_is_directory=True,
    )

    with pytest.raises(SpeakingError) as error:
        node_factory(retain_audio=True)

    assert error.value.code == "INVALID_PARAMETER"


def test_successful_audio_retention(
    node,
    audio_backend,
    tmp_path,
):
    root = tmp_path / "retained"
    root.mkdir(mode=0o700)

    node.retain_audio = True
    node._retention_root = root

    assert call_service(
        node,
        "Hello.",
    ) == "OK"

    path = audio_backend["paths"][0]

    assert path.is_file()
    assert path.parent.parent == root

    assert path.read_bytes() == b"mock audio"

    assert stat.S_IMODE(
        path.stat().st_mode
    ) == 0o600

    assert node._is_ready()


def test_failed_audio_not_retained(
    node,
    audio_backend,
    tmp_path,
):
    root = tmp_path / "retained"
    root.mkdir(mode=0o700)

    node.retain_audio = True
    node._retention_root = root

    audio_backend[
        "playback"
    ].side_effect = component_error(
        "PLAYBACK_FAILED",
        "playback",
    )

    assert call_service(
        node,
        "Hello.",
    ) == "ERROR_PLAYBACK_FAILED"

    assert list(root.iterdir()) == []
    assert node._is_ready()


def test_unrelated_file_preserved(
    node,
    audio_backend,
    tmp_path,
):
    unrelated = tmp_path / "existing.mp3"
    unrelated.write_bytes(b"existing content")

    assert call_service(
        node,
        "Hello.",
    ) == "OK"

    assert unrelated.read_bytes() == (
        b"existing content"
    )


def test_existing_retained_audio_preserved(
    node,
    audio_backend,
    tmp_path,
):
    root = tmp_path / "retained"
    root.mkdir(mode=0o700)

    previous = root / "previous_request"
    previous.mkdir()

    old_audio = previous / "speech.mp3"
    old_audio.write_bytes(b"previous audio")

    node.retain_audio = True
    node._retention_root = root

    assert call_service(
        node,
        "Hello.",
    ) == "OK"

    assert old_audio.read_bytes() == (
        b"previous audio"
    )

    assert len(list(root.iterdir())) == 2


# ============================================================
# H. Request locking
# ============================================================


def test_busy_request_rejected(
    node,
    audio_backend,
):
    assert node._request_lock.acquire(blocking=False)

    try:
        assert call_service(
            node,
            "Hello.",
        ) == "ERROR_BUSY"

        audio_backend[
            "synthesis"
        ].assert_not_called()

        audio_backend[
            "playback"
        ].assert_not_called()

    finally:
        node._request_lock.release()


def test_lock_covers_complete_operation(
    node,
    audio_backend,
):
    original_synthesis = audio_backend[
        "synthesis"
    ].side_effect

    original_playback = audio_backend[
        "playback"
    ].side_effect

    original_cleanup = (
        node._cleanup_request_directory
    )

    def synthesize(text, path):
        assert node._request_lock.locked()

        return original_synthesis(text, path)

    def play(path):
        assert node._request_lock.locked()

        return original_playback(path)

    def cleanup(directory):
        assert node._request_lock.locked()

        original_cleanup(directory)

    audio_backend[
        "synthesis"
    ].side_effect = synthesize

    audio_backend[
        "playback"
    ].side_effect = play

    with patch.object(
        node,
        "_cleanup_request_directory",
        side_effect=cleanup,
    ):
        assert call_service(
            node,
            "Hello.",
        ) == "OK"

    assert_lock_released(node)


def test_nested_request_rejected(
    node,
    audio_backend,
):
    original = audio_backend[
        "synthesis"
    ].side_effect

    def synthesize(text, path):
        assert call_service(
            node,
            "Second request",
        ) == "ERROR_BUSY"

        return original(text, path)

    audio_backend[
        "synthesis"
    ].side_effect = synthesize

    assert call_service(
        node,
        "First request",
    ) == "OK"

    assert audio_backend[
        "synthesis"
    ].call_count == 1

    assert audio_backend[
        "playback"
    ].call_count == 1

    assert_lock_released(node)


# ============================================================
# I. Fail-closed resource safety
# ============================================================


def test_unsafe_synthesis_preserves_directory(
    node,
    audio_backend,
    tmp_path,
):
    def unsafe_synthesis(text, path):
        Path(path).write_bytes(b"partial audio")

        raise component_error(
            "RESOURCE_NOT_SAFE",
            "synthesis_cleanup",
        )

    audio_backend[
        "synthesis"
    ].side_effect = unsafe_synthesis

    assert call_service(
        node,
        "Hello.",
    ) == "ERROR_RESOURCE_NOT_SAFE"

    directories = request_directories(tmp_path)

    assert len(directories) == 1

    assert (
        directories[0] / "speech.mp3"
    ).read_bytes() == b"partial audio"

    audio_backend["playback"].assert_not_called()

    assert not node._is_ready()

    assert_lock_released(node)


def test_unsafe_playback_preserves_audio(
    node,
    audio_backend,
):
    audio_backend[
        "playback"
    ].side_effect = component_error(
        "RESOURCE_NOT_SAFE",
        "playback_cleanup",
    )

    assert call_service(
        node,
        "Hello.",
    ) == "ERROR_RESOURCE_NOT_SAFE"

    assert audio_backend[
        "paths"
    ][0].is_file()

    assert not node._is_ready()

    assert_lock_released(node)


@pytest.mark.parametrize(
    "component",
    ["_synthesizer", "_player"],
)
def test_unsafe_component_blocks_request(
    node,
    audio_backend,
    component,
):
    instance = getattr(node, component)

    instance._resource_safe = False

    assert call_service(
        node,
        "Hello.",
    ) == "ERROR_RESOURCE_NOT_SAFE"

    audio_backend["synthesis"].assert_not_called()
    audio_backend["playback"].assert_not_called()

    assert not node._is_ready()


def test_cleanup_failure(
    node,
    audio_backend,
):
    with patch.object(
        node,
        "_cleanup_request_directory",
        side_effect=PermissionError(
            "Controlled cleanup failure"
        ),
    ):
        assert call_service(
            node,
            "Hello.",
        ) == "ERROR_RESOURCE_NOT_SAFE"

    assert audio_backend[
        "paths"
    ][0].exists()

    assert not node._resource_safe
    assert not node._is_ready()

    assert_lock_released(node)


def test_unexpected_directory_contents_preserved(
    node,
    audio_backend,
):
    original = audio_backend[
        "synthesis"
    ].side_effect

    def synthesize(text, path):
        result = original(text, path)

        unexpected = Path(path).parent / "other.txt"

        unexpected.write_text(
            "Do not delete",
            encoding="utf-8",
        )

        return result

    audio_backend[
        "synthesis"
    ].side_effect = synthesize

    assert call_service(
        node,
        "Hello.",
    ) == "ERROR_RESOURCE_NOT_SAFE"

    directory = audio_backend[
        "paths"
    ][0].parent

    assert (
        directory / "other.txt"
    ).read_text(
        encoding="utf-8"
    ) == "Do not delete"

    assert not node._is_ready()


def test_unexpected_exception_fail_closed(
    node,
    audio_backend,
):
    audio_backend[
        "playback"
    ].side_effect = RuntimeError(
        "Unexpected playback exception"
    )

    assert call_service(
        node,
        "Hello.",
    ) == "ERROR_RESOURCE_NOT_SAFE"

    assert audio_backend[
        "paths"
    ][0].exists()

    assert not node._is_ready()

    assert_lock_released(node)


def test_interrupted_operation_fail_closed(
    node,
    audio_backend,
):
    audio_backend[
        "playback"
    ].side_effect = KeyboardInterrupt()

    with pytest.raises(KeyboardInterrupt):
        call_service(node, "Hello.")

    assert audio_backend[
        "paths"
    ][0].exists()

    assert not node._is_ready()

    assert_lock_released(node)


def test_unsafe_state_cannot_reset_automatically(
    node,
    audio_backend,
):
    node._mark_unsafe()

    for _ in range(3):
        assert call_service(
            node,
            "Hello.",
        ) == "ERROR_RESOURCE_NOT_SAFE"

    audio_backend["synthesis"].assert_not_called()
    audio_backend["playback"].assert_not_called()

    assert not node._resource_safe
    assert not node._is_ready()


def test_directory_allocation_failure(
    node,
    audio_backend,
):
    with patch.object(
        node,
        "_create_request_directory",
        side_effect=PermissionError(
            "Cannot allocate directory"
        ),
    ):
        assert call_service(
            node,
            "Hello.",
        ) == "ERROR_RESOURCE_NOT_SAFE"

    audio_backend["synthesis"].assert_not_called()
    audio_backend["playback"].assert_not_called()

    assert not node._is_ready()

    assert_lock_released(node)


# ============================================================
# J. Metrics and logging privacy
# ============================================================


def test_successful_metrics(
    node,
    audio_backend,
):
    with patch.object(
        node,
        "_log_metrics",
    ) as metrics:

        assert call_service(
            node,
            "Hello.",
        ) == "OK"

        metrics.assert_called_once()

        values = metrics.call_args.kwargs

        assert values["status"] == "OK"
        assert values["text_length"] == 6

        assert values[
            "synthesis_result"
        ].synthesis_duration == 0.1

        assert values[
            "playback_result"
        ].audio_duration == 1.0

        assert values[
            "total_duration"
        ] >= 0.0


def test_failure_metrics(
    node,
    audio_backend,
):
    audio_backend[
        "synthesis"
    ].side_effect = component_error("TTS_FAILED")

    with patch.object(
        node,
        "_log_metrics",
    ) as metrics:

        assert call_service(
            node,
            "Hello.",
        ) == "ERROR_TTS_FAILED"

        values = metrics.call_args.kwargs

        assert values["status"] == "ERROR_TTS_FAILED"
        assert values["text_length"] == 6
        assert values["synthesis_result"] is None
        assert values["playback_result"] is None


def test_metrics_disabled(
    node,
    audio_backend,
):
    node.enable_metrics = False

    with patch.object(
        node,
        "_log_metrics",
    ) as metrics:

        assert call_service(
            node,
            "Hello.",
        ) == "OK"

        metrics.assert_not_called()


def test_default_logging_privacy(
    node,
    audio_backend,
):
    sensitive_text = "PRIVATE_TEST_SPEECH"

    logger = Mock()

    with patch.object(
        node,
        "get_logger",
        return_value=logger,
    ):
        assert call_service(
            node,
            sensitive_text,
        ) == "OK"

    assert sensitive_text not in str(
        logger.mock_calls
    )


def test_explicit_text_logging(
    node,
    audio_backend,
):
    node.log_text = True

    logger = Mock()

    with patch.object(
        node,
        "get_logger",
        return_value=logger,
    ):
        assert call_service(
            node,
            "VISIBLE_TEST_SPEECH",
        ) == "OK"

    assert "VISIBLE_TEST_SPEECH" in str(
        logger.info.call_args_list
    )


def test_error_details_not_logged(
    node,
    audio_backend,
):
    audio_backend[
        "synthesis"
    ].side_effect = SpeakingError(
        "TTS_FAILED",
        "PRIVATE_ERROR_DETAILS",
        "synthesis",
    )

    logger = Mock()

    with patch.object(
        node,
        "get_logger",
        return_value=logger,
    ):
        assert call_service(
            node,
            "Hello.",
        ) == "ERROR_TTS_FAILED"

    assert "PRIVATE_ERROR_DETAILS" not in str(
        logger.mock_calls
    )


# ============================================================
# K. Shutdown and lifecycle
# ============================================================


def test_not_ready_request_rejected(
    node,
    audio_backend,
):
    node._ready = False

    assert call_service(
        node,
        "Hello.",
    ) == "ERROR_NOT_READY"

    audio_backend["synthesis"].assert_not_called()
    audio_backend["playback"].assert_not_called()


def test_shutdown_request_rejected(
    node,
    audio_backend,
):
    node._shutting_down = True

    assert call_service(
        node,
        "Hello.",
    ) == "ERROR_SHUTTING_DOWN"

    audio_backend["synthesis"].assert_not_called()
    audio_backend["playback"].assert_not_called()

    assert not node._is_ready()


def test_shutdown_revokes_readiness(node):
    node._shutting_down = True

    with patch.object(
        node,
        "readiness_publisher",
    ) as publisher:

        node.publish_readiness()

        message = publisher.publish.call_args.args[0]

        assert message.data is False


def test_destroy_node_lifecycle(node_factory):
    node = node_factory()

    # Observe readiness revocation without destroying
    # the underlying ROS resources twice.

    with patch.object(
        node,
        "publish_readiness",
    ) as publish, patch.object(
        node.heartbeat_timer,
        "cancel",
    ) as cancel, patch(
        "rclpy.node.Node.destroy_node",
    ):

        node.destroy_node()

        publish.assert_called_once()
        cancel.assert_called_once()

        assert node._shutting_down
        assert not node._ready
        assert not node._is_ready()
