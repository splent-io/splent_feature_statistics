const path = require("path");

module.exports = {
    entry: path.resolve(__dirname, "./scripts.js"),
    output: {
        filename: "statistics.bundle.js",
        path: path.resolve(__dirname, "../dist"),
        module: true,
    },
    experiments: {
        outputModule: true,
    },
    resolve: {
        fallback: { fs: false },
        // webpack runs from the product root and a feature cannot add to the
        // product's node_modules, so Chart.js (the version uvlhub pinned) ships
        // in assets/vendor; its UMD build registers every chart type, as
        // chart.js/auto does.
        alias: {
            "chart.js/auto$": path.resolve(__dirname, "../vendor/chart.js-4.5.1.umd.min.js"),
        },
    },
    mode: "development",
    devtool: "source-map",
};
