"""Signal handlers for splent_feature_statistics.

The dataset and hubfile services announce a visit or a download with a
signal and the counting happens here, in the registry of use (usage.py),
so neither of them imports this feature and a product without it still
works. A file's visit counts for its dataset's visibility and owner.
"""

from splent_framework.signals.signal_utils import connect_signal

from splent_io.splent_feature_statistics import usage
from splent_io.splent_feature_statistics.models import DATASET, DOWNLOAD, HUBFILE, VIEW


@connect_signal("dataset-viewed", "splent_feature_statistics")
def on_dataset_viewed(sender, dataset, **kwargs):
    usage.record(DATASET, dataset.id, VIEW, dataset)


@connect_signal("dataset-downloaded", "splent_feature_statistics")
def on_dataset_downloaded(sender, dataset, **kwargs):
    usage.record(DATASET, dataset.id, DOWNLOAD, dataset)


@connect_signal("hubfile-viewed", "splent_feature_statistics")
def on_hubfile_viewed(sender, hubfile, **kwargs):
    usage.record(HUBFILE, hubfile.id, VIEW, getattr(hubfile, "dataset", None))


@connect_signal("hubfile-downloaded", "splent_feature_statistics")
def on_hubfile_downloaded(sender, hubfile, **kwargs):
    usage.record(HUBFILE, hubfile.id, DOWNLOAD, getattr(hubfile, "dataset", None))
