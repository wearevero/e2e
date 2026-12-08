export default function (config) {
  config.addPassthroughCopy({ "src/assets": "assets" });
  config.addWatchTarget("src/assets/");

  return {
    dir: {
      input: "src",
      output: "_site",
      includes: "_includes",
      data: "_data",
    },
    templateFormats: ["liquid"],
    htmlTemplateEngine: "liquid",
  };
}
