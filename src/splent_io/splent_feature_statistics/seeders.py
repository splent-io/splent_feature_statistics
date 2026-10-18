from splent_framework.seeders.BaseSeeder import BaseSeeder

from splent_io.splent_feature_statistics.models import Statistics


class StatisticsSeeder(BaseSeeder):
    def run(self):
        data = [
            Statistics(
                datasets_viewed=0,
                feature_models_viewed=0,
                datasets_downloaded=0,
                feature_models_downloaded=0,
            )
        ]

        self.seed(data)
