
"""Unit tests for the asynchronous WordsPublisher node."""

from concurrent.futures import Future
from pathlib import Path
from time import perf_counter
from unittest.mock import patch

import pytest
import rclpy
from rclpy.signals import SignalHandlerOptions
from std_msgs.msg import String

from hearing.errors import HearingError
from hearing.speech_recognizer import TranscriptionResult
from hearing.words_publisher import WordsPublisher


MODULE = "hearing.words_publisher"


# ---------------------------------------------------------
# Fixtures and test helpers
# ---------------------------------------------------------


@pytest.fixture
def ros_context():
    """Initialize and release the ROS context."""

    rclpy.init(
        args=[],
        signal_handler_options=SignalHandlerOptions.NO,
    )

    try:
        yield

    finally:
        if rclpy.ok():
            rclpy.shutdown()



@pytest.fixture
def node(ros_context):
    """Create a real ROS node with mocked inference resources."""

    with (
        patch(f"{MODULE}.SpeechRecognizer") as recognizer_class,
        patch(f"{MODULE}.ThreadPoolExecutor") as worker_class,
    ):
        recognizer = recognizer_class.return_value

        recognizer.is_ready = True
        recognizer.model_name = "base.en"
        recognizer.device = "cpu"
        recognizer.model_load_duration = 0.9

        worker = worker_class.return_value

        pending_futures = []

        def submit_task(*args, **kwargs):
            """Create and track a controlled Future."""

            future = Future()
            pending_futures.append(future)

            return future

        def shutdown_worker(wait=True, cancel_futures=False):
            """Simulate executor shutdown for pending tasks."""

            if cancel_futures:
                for future in pending_futures:
                    if not future.done():
                        future.cancel()

        worker.submit.side_effect = submit_task
        worker.shutdown.side_effect = shutdown_worker

        publisher = WordsPublisher()

        try:
            yield publisher

        finally:
            # Prevent unresolved mock Futures from blocking teardown.
            future = publisher._transcription_future

            if future is not None and not future.done():
                future.cancel()

            publisher.destroy_node()



def recording_message(path="/tmp/test_recording.wav"):
    """Create a recording-path message."""

    message = String()
    message.data = str(path)

    return message


def transcription_result(text="Hello robot"):
    """Create a deterministic transcription result."""

    return TranscriptionResult(
        text=text,
        audio_duration=8.0,
        inference_duration=1.5,
        real_time_factor=0.1875,
    )


def completed_task(node, result=None, error=None):
    """Install a completed transcription Future."""

    future = Future()

    if error is not None:
        future.set_exception(error)
    else:
        future.set_result(result)

    node._busy = True
    node._transcription_started_at = perf_counter()
    node._transcription_future = future

    return future


def assert_task_released(node):
    """Verify that the transcription slot is released."""

    assert node._busy is False
    assert node._transcription_future is None
    assert node._transcription_started_at is None


# ---------------------------------------------------------
# Initialization and configuration
# ---------------------------------------------------------


def test_node_initialization(node):
    """Verify successful node initialization."""

    assert node.get_name() == "words_publisher"

    assert node._ready is True
    assert node._busy is False
    assert node._resource_safe is True
    assert node._shutting_down is False

    assert node._worker is not None
    assert node.result_timer is not None
    assert node.heartbeat_timer is not None

    assert node._recognizer.is_ready

    node._recognizer.load_model.assert_called_once()

    assert_task_released(node)


def test_ros_interfaces(node):
    """Verify the default ROS communication interfaces."""

    assert (
        node.recording_subscription.topic_name
        == "/recording"
    )

    assert node.words_publisher.topic_name == "/words"

    assert (
        node.readiness_publisher.topic_name
        == "/status/stt_ready"
    )

    assert (
        node.turn_result_publisher.topic_name
        == "/status/turn_result"
    )


@pytest.mark.parametrize(
    "name, expected",
    [
        ("model_name", "base.en"),
        ("device", "cpu"),
        ("cpu_threads", 2),
        ("model_cache_directory", "~/.cache/whisper"),
        ("stt_language", "en"),
        ("fp16", False),
        ("temperature", 0.0),
        ("sample_rate", 16000),
        ("channels", 1),
        ("recording_topic", "recording"),
        ("words_topic", "words"),
        ("heartbeat_interval", 1.0),
        ("log_transcription", False),
        ("enable_metrics", True),
    ],
)
def test_startup_parameters(node, name, expected):
    """Verify parameter defaults and read-only descriptors."""

    assert node.get_parameter(name).value == expected

    descriptor = node.describe_parameter(name)

    assert descriptor.read_only is True


@pytest.mark.parametrize(
    "parameter, value",
    [
        ("recording_topic", ""),
        ("recording_topic", "   "),
        ("words_topic", ""),
        ("words_topic", "   "),
        ("heartbeat_interval", 0.0),
        ("heartbeat_interval", -1.0),
        ("heartbeat_interval", float("inf")),
        ("heartbeat_interval", float("nan")),
        ("heartbeat_interval", True),
        ("log_transcription", "false"),
        ("enable_metrics", 1),
    ],
)
def test_invalid_node_configuration(
    node,
    parameter,
    value,
):
    """Reject invalid ROS-specific configuration values."""

    original_get_parameter = node._get_parameter

    def overridden_parameter(name):
        if name == parameter:
            return value

        return original_get_parameter(name)

    with patch.object(
        node,
        "_get_parameter",
        side_effect=overridden_parameter,
    ):
        with pytest.raises(HearingError) as exc_info:
            node._validate_node_configuration()

    assert exc_info.value.code == "INVALID_PARAMETER"
    assert exc_info.value.stage == "stt_initialization"


def test_model_loading_failure(ros_context):
    """Reject startup when the model cannot be loaded."""

    error = HearingError(
        code="MODEL_LOAD_FAILED",
        message="Simulated model loading failure",
        stage="model_loading",
    )

    with (
        patch(f"{MODULE}.SpeechRecognizer") as recognizer,
        patch(f"{MODULE}.ThreadPoolExecutor") as worker,
    ):
        recognizer.return_value.load_model.side_effect = error

        with pytest.raises(HearingError) as exc_info:
            WordsPublisher()

        assert exc_info.value.code == "MODEL_LOAD_FAILED"

        worker.assert_not_called()

    assert rclpy.ok()


def test_conflicting_topics(ros_context):
    """Reject identical recording and words topics."""

    original_get_parameter = WordsPublisher._get_parameter

    def overridden_parameter(self, name):
        if name == "words_topic":
            return "recording"

        return original_get_parameter(self, name)

    with (
        patch(f"{MODULE}.SpeechRecognizer") as recognizer,
        patch(f"{MODULE}.ThreadPoolExecutor") as worker,
        patch.object(
            WordsPublisher,
            "_get_parameter",
            overridden_parameter,
        ),
    ):
        with pytest.raises(HearingError) as exc_info:
            WordsPublisher()

        assert exc_info.value.code == "INVALID_PARAMETER"

        recognizer.return_value.load_model.assert_not_called()
        worker.assert_not_called()


# ---------------------------------------------------------
# Readiness management
# ---------------------------------------------------------


@pytest.mark.parametrize(
    "ready, busy, safe, model_ready, expected",
    [
        (True, False, True, True, True),
        (True, True, True, True, True),
        (False, False, True, True, False),
        (True, False, False, True, False),
        (True, False, True, False, False),
    ],
)
def test_readiness_states(
    node,
    ready,
    busy,
    safe,
    model_ready,
    expected,
):
    """Verify readiness independently of the busy state."""

    node._ready = ready
    node._busy = busy
    node._resource_safe = safe
    node._recognizer.is_ready = model_ready

    with patch.object(
        node.readiness_publisher,
        "publish",
    ) as publish:
        node.publish_readiness()

        publish.assert_called_once()

        assert publish.call_args[0][0].data is expected


# ---------------------------------------------------------
# Task submission
# ---------------------------------------------------------


def test_accept_recording(node):
    """Accept a valid recording-path message."""

    node.recording_callback(recording_message())

    assert node._busy is True
    assert node._transcription_future is not None
    assert node._transcription_started_at is not None

    node._worker.submit.assert_called_once_with(
        node.start_transcription,
        Path("/tmp/test_recording.wav"),
    )


def test_reject_concurrent_recording(node):
    """Reject a second recording while the node is busy."""

    node.recording_callback(recording_message())

    first_future = node._transcription_future

    with patch.object(
        node.turn_result_publisher,
        "publish",
    ) as events:
        node.recording_callback(
            recording_message("/tmp/another.wav")
        )

        events.assert_not_called()

    assert node._transcription_future is first_future
    assert node._busy is True

    node._worker.submit.assert_called_once()


@pytest.mark.parametrize(
    "state",
    [
        "not_ready",
        "unsafe",
        "model_unavailable",
        "shutting_down",
    ],
)
def test_reject_unavailable_node(node, state):
    """Reject requests when transcription is unavailable."""

    if state == "not_ready":
        node._ready = False

    elif state == "unsafe":
        node._resource_safe = False

    elif state == "model_unavailable":
        node._recognizer.is_ready = False

    elif state == "shutting_down":
        node._shutting_down = True

    try:
        with patch.object(
            node.turn_result_publisher,
            "publish",
        ) as events:
            node.recording_callback(recording_message())

            events.assert_not_called()

        node._worker.submit.assert_not_called()

        assert_task_released(node)

    finally:
        # Allow fixture teardown to destroy the real ROS node.
        node._shutting_down = False


@pytest.mark.parametrize("path", ["", " ", "\t\n"])
def test_empty_recording_path(node, path):
    """Reject empty recording paths without starting inference."""

    with patch.object(
        node.turn_result_publisher,
        "publish",
    ) as events:
        node.recording_callback(recording_message(path))

        events.assert_called_once()

        assert events.call_args[0][0].data == "stt_failed"

    node._worker.submit.assert_not_called()

    assert node._ready is True
    assert node._resource_safe is True

    assert_task_released(node)


def test_worker_submission_failure(node):
    """Disable readiness when task submission fails."""

    node._worker.submit.side_effect = RuntimeError(
        "Simulated executor failure"
    )

    with (
        patch.object(
            node.readiness_publisher,
            "publish",
        ) as readiness,
        patch.object(
            node.turn_result_publisher,
            "publish",
        ) as events,
    ):
        node.recording_callback(recording_message())

        readiness.assert_called_once()
        events.assert_called_once()

        assert readiness.call_args[0][0].data is False
        assert events.call_args[0][0].data == "stt_failed"

    assert node._ready is False
    assert node._resource_safe is False

    assert_task_released(node)


def test_start_transcription(node):
    """Delegate transcription to the recognition engine."""

    path = Path("/tmp/test_recording.wav")
    expected = transcription_result()

    node._recognizer.transcribe.return_value = expected

    actual = node.start_transcription(path)

    assert actual is expected

    node._recognizer.transcribe.assert_called_once_with(
        path
    )


# ---------------------------------------------------------
# Result processing
# ---------------------------------------------------------


def test_no_pending_task(node):
    """Do nothing when no transcription task exists."""

    with (
        patch.object(node.words_publisher, "publish") as words,
        patch.object(
            node.turn_result_publisher,
            "publish",
        ) as events,
    ):
        node.process_transcription_result()

        words.assert_not_called()
        events.assert_not_called()

    assert_task_released(node)


def test_pending_task(node):
    """Preserve an unfinished transcription task."""

    node.recording_callback(recording_message())

    future = node._transcription_future

    with (
        patch.object(node.words_publisher, "publish") as words,
        patch.object(
            node.turn_result_publisher,
            "publish",
        ) as events,
    ):
        node.process_transcription_result()

        words.assert_not_called()
        events.assert_not_called()

    assert node._busy is True
    assert node._transcription_future is future


def test_successful_transcription(node):
    """Publish recognized text and a completion event."""

    completed_task(
        node,
        result=transcription_result(),
    )

    with (
        patch.object(node.words_publisher, "publish") as words,
        patch.object(
            node.turn_result_publisher,
            "publish",
        ) as events,
    ):
        node.process_transcription_result()

        words.assert_called_once()
        events.assert_called_once()

        assert words.call_args[0][0].data == "Hello robot"
        assert events.call_args[0][0].data == "stt_completed"

    assert node._ready is True
    assert node._resource_safe is True

    assert_task_released(node)


def test_empty_transcription(node):
    """Publish a no-text event without publishing words."""

    completed_task(
        node,
        result=transcription_result(""),
    )

    with (
        patch.object(node.words_publisher, "publish") as words,
        patch.object(
            node.turn_result_publisher,
            "publish",
        ) as events,
    ):
        node.process_transcription_result()

        words.assert_not_called()
        events.assert_called_once()

        assert events.call_args[0][0].data == "stt_no_text"

    assert node._ready is True
    assert node._resource_safe is True

    assert_task_released(node)


def test_duplicate_result_prevention(node):
    """Prevent repeated publication of a completed Future."""

    completed_task(
        node,
        result=transcription_result(),
    )

    with (
        patch.object(node.words_publisher, "publish") as words,
        patch.object(
            node.turn_result_publisher,
            "publish",
        ) as events,
    ):
        node.process_transcription_result()
        node.process_transcription_result()
        node.process_transcription_result()

        words.assert_called_once()
        events.assert_called_once()

    assert_task_released(node)


# ---------------------------------------------------------
# Error handling and recovery
# ---------------------------------------------------------


@pytest.mark.parametrize(
    "error_code",
    [
        "FILE_NOT_FOUND",
        "INVALID_WAV",
        "INVALID_PARAMETER",
        "TRANSCRIPTION_FAILED",
        "INVALID_TRANSCRIPTION",
    ],
)
def test_recoverable_transcription_failure(
    node,
    error_code,
):
    """Release failed tasks without disabling the node."""

    error = HearingError(
        code=error_code,
        message="Simulated recoverable failure",
        stage="transcription",
    )

    completed_task(node, error=error)

    with (
        patch.object(node.words_publisher, "publish") as words,
        patch.object(
            node.turn_result_publisher,
            "publish",
        ) as events,
    ):
        node.process_transcription_result()

        words.assert_not_called()
        events.assert_called_once()

        assert events.call_args[0][0].data == "stt_failed"

    assert node._ready is True
    assert node._resource_safe is True

    assert_task_released(node)


@pytest.mark.parametrize(
    "error_code",
    [
        "MODEL_NOT_READY",
        "BUSY",
        "RESOURCE_NOT_SAFE",
        "UNKNOWN_ERROR",
    ],
)
def test_unsafe_transcription_failure(
    node,
    error_code,
):
    """Disable readiness when resource safety is uncertain."""

    error = HearingError(
        code=error_code,
        message="Simulated unsafe failure",
        stage="transcription",
    )

    completed_task(node, error=error)

    with (
        patch.object(node.words_publisher, "publish") as words,
        patch.object(
            node.turn_result_publisher,
            "publish",
        ) as events,
        patch.object(
            node.readiness_publisher,
            "publish",
        ) as readiness,
    ):
        node.process_transcription_result()

        words.assert_not_called()
        events.assert_called_once()
        readiness.assert_called_once()

        assert events.call_args[0][0].data == "stt_failed"
        assert readiness.call_args[0][0].data is False

    assert node._ready is False
    assert node._resource_safe is False

    assert_task_released(node)


def test_unexpected_transcription_failure(node):
    """Fail safely when the worker raises an unknown exception."""

    completed_task(
        node,
        error=RuntimeError("Unexpected worker failure"),
    )

    with (
        patch.object(node.words_publisher, "publish") as words,
        patch.object(
            node.turn_result_publisher,
            "publish",
        ) as events,
        patch.object(
            node.readiness_publisher,
            "publish",
        ) as readiness,
    ):
        node.process_transcription_result()

        words.assert_not_called()
        events.assert_called_once()
        readiness.assert_called_once()

        assert events.call_args[0][0].data == "stt_failed"
        assert readiness.call_args[0][0].data is False

    assert node._ready is False
    assert node._resource_safe is False

    assert_task_released(node)


@pytest.mark.parametrize(
    "result",
    [
        None,
        "unexpected string",
        {"text": "unexpected dictionary"},
    ],
)
def test_invalid_result_type(node, result):
    """Reject invalid results returned by the worker."""

    completed_task(node, result=result)

    with (
        patch.object(node.words_publisher, "publish") as words,
        patch.object(
            node.turn_result_publisher,
            "publish",
        ) as events,
    ):
        node.process_transcription_result()

        words.assert_not_called()
        events.assert_called_once()

        assert events.call_args[0][0].data == "stt_failed"

    assert node._ready is False
    assert node._resource_safe is False

    assert_task_released(node)


def test_recovery_after_failure(node):
    """Accept and complete another task after a recoverable error."""

    completed_task(
        node,
        error=HearingError(
            code="INVALID_WAV",
            message="Simulated invalid audio",
            stage="audio_validation",
        ),
    )

    with (
        patch.object(node.words_publisher, "publish") as words,
        patch.object(
            node.turn_result_publisher,
            "publish",
        ) as events,
    ):
        node.process_transcription_result()

        assert_task_released(node)
        assert node._ready is True

        node.recording_callback(recording_message())

        assert node._busy is True

        node._transcription_future.set_result(
            transcription_result("Recovered successfully")
        )

        node.process_transcription_result()

        words.assert_called_once()

        assert (
            words.call_args[0][0].data
            == "Recovered successfully"
        )

        assert [
            call.args[0].data
            for call in events.call_args_list
        ] == [
            "stt_failed",
            "stt_completed",
        ]

    assert node._ready is True
    assert node._resource_safe is True

    assert_task_released(node)


# ---------------------------------------------------------
# Publication and file ownership
# ---------------------------------------------------------


@pytest.mark.parametrize("text", ["", " ", "\t\n"])
def test_publish_empty_words(node, text):
    """Prevent direct publication of blank text."""

    with patch.object(
        node.words_publisher,
        "publish",
    ) as words:
        node.publish_words(text)

        words.assert_not_called()


def test_audio_file_preservation(node, tmp_path):
    """Verify that the node does not delete input files."""

    audio_path = tmp_path / "recording.wav"
    original_content = b"simulated audio content"

    audio_path.write_bytes(original_content)

    node.recording_callback(
        recording_message(audio_path)
    )

    node._transcription_future.set_result(
        transcription_result()
    )

    with (
        patch.object(node.words_publisher, "publish"),
        patch.object(node.turn_result_publisher, "publish"),
    ):
        node.process_transcription_result()

    assert audio_path.is_file()
    assert audio_path.read_bytes() == original_content

    assert_task_released(node)


# ---------------------------------------------------------
# Shutdown and resource lifecycle
# ---------------------------------------------------------


def test_suppress_publication_during_shutdown(node):
    """Suppress text and outcome events during shutdown."""

    node._shutting_down = True

    try:
        with (
            patch.object(
                node.words_publisher,
                "publish",
            ) as words,
            patch.object(
                node.turn_result_publisher,
                "publish",
            ) as events,
        ):
            node.publish_words("Do not publish")
            node.publish_turn_result("stt_completed")

            words.assert_not_called()
            events.assert_not_called()

    finally:
        node._shutting_down = False


def test_completed_task_during_shutdown(node):
    """Release a completed task without publishing its result."""

    completed_task(
        node,
        result=transcription_result(),
    )

    node._shutting_down = True

    try:
        with (
            patch.object(
                node.words_publisher,
                "publish",
            ) as words,
            patch.object(
                node.turn_result_publisher,
                "publish",
            ) as events,
        ):
            node.process_transcription_result()

            words.assert_not_called()
            events.assert_not_called()

        assert_task_released(node)

    finally:
        node._shutting_down = False


def test_idle_shutdown(node):
    """Release worker resources during idle shutdown."""

    worker = node._worker

    with patch.object(
        node.readiness_publisher,
        "publish",
    ) as readiness:
        node.destroy_node()

        readiness.assert_called_once()

        assert readiness.call_args[0][0].data is False

    worker.shutdown.assert_called_once_with(
        wait=True,
        cancel_futures=True,
    )

    assert node._shutting_down is True
    assert node._ready is False

    assert_task_released(node)


def test_active_task_shutdown(node):
    """Consume the final worker result without publication."""

    node.recording_callback(recording_message())

    future = node._transcription_future
    worker = node._worker

    def finish_worker(**kwargs):
        future.set_result(
            transcription_result("Shutdown result")
        )

    worker.shutdown.side_effect = finish_worker

    with (
        patch.object(node.words_publisher, "publish") as words,
        patch.object(
            node.turn_result_publisher,
            "publish",
        ) as events,
    ):
        node.destroy_node()

        words.assert_not_called()
        events.assert_not_called()

    worker.shutdown.assert_called_once_with(
        wait=True,
        cancel_futures=True,
    )

    assert future.done()
    assert node._shutting_down is True
    assert node._ready is False

    assert_task_released(node)


def test_repeated_shutdown(node):
    """Prevent duplicate worker shutdown operations."""

    worker = node._worker

    node.destroy_node()
    node.destroy_node()

    worker.shutdown.assert_called_once_with(
        wait=True,
        cancel_futures=True,
    )
