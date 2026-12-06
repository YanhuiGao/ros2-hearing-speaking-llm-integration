"""Hardware-independent regression tests for RecordingPublisher."""

from concurrent.futures import Future
from time import perf_counter
from unittest.mock import patch

import pytest
import rclpy
from rclpy.signals import SignalHandlerOptions
from std_srvs.srv import Trigger

from hearing import recording_publisher as module
from hearing.audio_utils import WavInfo
from hearing.errors import HearingError


@pytest.fixture
def node(tmp_path):
    """Create real ROS interfaces without accessing audio hardware."""
    rclpy.init(args=[], signal_handler_options=SignalHandlerOptions.NO)
    instance = None
    try:
        with patch.object(module, "AudioRecorder") as recorder, \
                patch.object(module, "ThreadPoolExecutor") as executor:
            recorder.return_value.recording_directory = tmp_path
            executor.return_value.submit.side_effect = lambda *args: Future()
            instance = module.RecordingPublisher()
            yield instance
    finally:
        try:
            if instance is not None:
                instance.destroy_node()
        finally:
            if rclpy.ok():
                rclpy.shutdown()


def request(node):
    return node.record_once_callback(Trigger.Request(), Trigger.Response())


def assert_rejected(node, reason):
    response = request(node)
    assert not response.success
    assert response.message == reason


def assert_released(node):
    assert not node._busy
    assert node._recording_future is None
    assert node._recording_started_at is None


def wav_info(tmp_path):
    return WavInfo(file_path=tmp_path / "recording.wav", sample_rate=16000,
                   channels=1, sample_width=2, frame_count=128000, duration=8.0)


def completed(node, result=None, error=None):
    future = Future()
    if error is None:
        future.set_result(result)
    else:
        future.set_exception(error)
    node._recording_future = future
    node._recording_started_at = perf_counter()
    node._busy = True
    return future


def test_node_initialization(node):
    assert node.get_name() == "recording_publisher"
    assert node.recording_publisher.topic_name == "/recording"
    assert node.readiness_publisher.topic_name == "/status/recording_ready"
    assert node.record_service.srv_name.lstrip("/") == "record_once"
    assert node.sample_rate == 16000
    assert node.channels == 1
    assert_released(node)


def test_initial_readiness(node):
    assert node._ready and node._resource_safe
    with patch.object(node.readiness_publisher, "publish") as publish:
        node.publish_readiness()
        assert publish.call_args[0][0].data is True


def test_readonly_parameters(node):
    for parameter in ("recording_duration", "audio_device", "sample_rate"):
        assert node.describe_parameter(parameter).read_only


def test_recording_request_accepted(node):
    response = request(node)
    assert response.success and response.message == "ACCEPTED"
    assert node._busy
    assert isinstance(node._recording_future, Future)
    assert node._recording_started_at is not None
    node._worker.submit.assert_called_once_with(node.start_recording)
    node._recording_future.set_exception(HearingError("RECORDING_FAILED", "test cleanup", "recording"))
    node.process_recording_result()


def test_busy_request_rejected(node):
    assert request(node).success
    future = node._recording_future
    assert_rejected(node, "BUSY")
    assert node._recording_future is future
    assert node._worker.submit.call_count == 1
    future.set_exception(HearingError("RECORDING_FAILED", "test cleanup", "recording"))
    node.process_recording_result()


def test_not_ready_request_rejected(node):
    node._ready = False
    assert_rejected(node, "NOT_READY")
    node._worker.submit.assert_not_called()


def test_unsafe_resource_request_rejected(node):
    node._resource_safe = False
    assert_rejected(node, "NOT_READY")
    node._worker.submit.assert_not_called()


def test_shutdown_request_rejected(node):
    node._shutting_down = True
    try:
        assert_rejected(node, "SHUTTING_DOWN")
        node._worker.submit.assert_not_called()
    finally:
        node._shutting_down = False


def test_worker_submission_failure(node):
    node._worker.submit.side_effect = RuntimeError("submission failed")
    assert_rejected(node, "INTERNAL_ERROR")
    assert_released(node)


def test_pending_future_ignored(node):
    assert request(node).success
    future = node._recording_future
    with patch.object(node, "publish_recording") as publish:
        node.process_recording_result()
        publish.assert_not_called()
        assert node._busy and node._recording_future is future
    future.set_exception(HearingError("RECORDING_FAILED", "test cleanup", "recording"))
    node.process_recording_result()


def test_successful_recording_publication(node, tmp_path):
    info = wav_info(tmp_path)
    completed(node, result=info)
    with patch.object(node.recording_publisher, "publish") as publish:
        node.process_recording_result()
        publish.assert_called_once()
        assert publish.call_args[0][0].data == str(info.file_path)
    assert_released(node)


@pytest.mark.parametrize("code", ["RECORDING_FAILED", "RECORDING_TIMEOUT"])
def test_recoverable_recording_failure(node, code):
    completed(node, error=HearingError(code, "test failure", "recording"))
    with patch.object(node, "publish_recording") as publish:
        node.process_recording_result()
        publish.assert_not_called()
    assert_released(node)
    assert node._ready and node._resource_safe
    assert request(node).success
    node._recording_future.set_exception(HearingError("RECORDING_FAILED", "test cleanup", "recording"))
    node.process_recording_result()


def test_unsafe_resource_failure(node):
    completed(node, error=HearingError("RESOURCE_NOT_SAFE", "cleanup failed", "recording_cleanup"))
    with patch.object(node.readiness_publisher, "publish") as publish:
        node.process_recording_result()
        assert publish.call_args[0][0].data is False
    assert not node._ready and not node._resource_safe
    assert_released(node)
    assert_rejected(node, "NOT_READY")


def test_unexpected_worker_failure(node):
    completed(node, error=RuntimeError("unexpected failure"))
    with patch.object(node, "publish_recording") as publish:
        node.process_recording_result()
        publish.assert_not_called()
    assert not node._ready and not node._resource_safe
    assert_released(node)
    assert_rejected(node, "NOT_READY")


def test_busy_state_reset(node, tmp_path):
    completed(node, result=wav_info(tmp_path))
    with patch.object(node, "publish_recording") as publish:
        node.process_recording_result()
        node.process_recording_result()
        publish.assert_called_once()
    assert_released(node)


def test_readiness_during_shutdown(node):
    node._shutting_down = True
    try:
        with patch.object(node.readiness_publisher, "publish") as publish:
            node.publish_readiness()
            assert publish.call_args[0][0].data is False
    finally:
        node._shutting_down = False


def test_shutdown_suppresses_publication(node, tmp_path):
    completed(node, result=wav_info(tmp_path))
    node._shutting_down = True
    try:
        with patch.object(node, "publish_recording") as publish:
            node.process_recording_result()
            publish.assert_not_called()
        assert_released(node)
    finally:
        node._shutting_down = False


def test_idle_shutdown_cleanup(node):
    worker = node._worker
    with patch.object(node.result_timer, "cancel", wraps=node.result_timer.cancel) as result_cancel, \
            patch.object(node.heartbeat_timer, "cancel", wraps=node.heartbeat_timer.cancel) as heartbeat_cancel:
        node.destroy_node()
        result_cancel.assert_called_once()
        heartbeat_cancel.assert_called_once()
    worker.shutdown.assert_called_once_with(wait=True, cancel_futures=True)
    assert node._shutting_down and not node._ready
    assert_released(node)
    node.destroy_node()
    assert worker.shutdown.call_count == 1


def test_active_worker_shutdown_cleanup(node, tmp_path):
    assert request(node).success
    future = node._recording_future
    worker = node._worker
    info = wav_info(tmp_path)

    def finish_worker(**kwargs):
        assert node._shutting_down and not node._ready
        future.set_result(info)

    worker.shutdown.side_effect = finish_worker
    with patch.object(node, "publish_recording") as publish:
        node.destroy_node()
        publish.assert_not_called()
    worker.shutdown.assert_called_once_with(wait=True, cancel_futures=True)
    assert future.done()
    assert_released(node)
