"""Signal handlers for splent_feature_statistics.

The dataset and hubfile services announce a visit or a download with a
signal and the counting happens here, so neither of them imports this
feature and a product without it still works.
"""

from splent_framework.signals.signal_utils import connect_signal


def _service():
    from splent_io.splent_feature_statistics.services import StatisticsService

    return StatisticsService()


@connect_signal("dataset-viewed", "splent_feature_statistics")
def on_dataset_viewed(sender, **kwargs):
    _service().increment_datasets_viewed()


@connect_signal("dataset-downloaded", "splent_feature_statistics")
def on_dataset_downloaded(sender, **kwargs):
    _service().increment_datasets_downloaded()


@connect_signal("hubfile-viewed", "splent_feature_statistics")
def on_hubfile_viewed(sender, **kwargs):
    _service().increment_feature_models_viewed()


@connect_signal("hubfile-downloaded", "splent_feature_statistics")
def on_hubfile_downloaded(sender, **kwargs):
    _service().increment_feature_models_downloaded()
