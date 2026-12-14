export default function (config) {
  config.addPassthroughCopy({ "src/assets": "assets" });
  config.addPassthroughCopy({ "src/assets/favicon.ico": "favicon.ico" }); // browsers ask /favicon.ico on their own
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
