module.exports = {
  apps : [
    {
      name: "jota-fastapi-railway",
      script: "main.py",
      interpreter: "./venv/Scripts/pythonw.exe",
      env: {
        NODE_ENV: "production",
      }
    },
    {
      name: "jota-wpp-manager-railway",
      script: "server.js",
      cwd: "./wpp-manager",
      env: {
        NODE_ENV: "production",
      }
    }
  ]
};
