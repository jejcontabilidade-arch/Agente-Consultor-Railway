module.exports = {
  apps : [
    {
      name: "jota-fastapi",
      script: "main.py",
      interpreter: "./venv/Scripts/pythonw.exe",
      env: {
        NODE_ENV: "production",
      }
    },
    {
      name: "jota-wpp-manager",
      script: "server.js",
      cwd: "./wpp-manager",
      env: {
        NODE_ENV: "production",
      }
    },
    {
      name: "jota-rq-worker",
      script: "src/worker.py",
      interpreter: "./venv/Scripts/pythonw.exe",
      env: {
        NODE_ENV: "production",
      }
    }
  ]
};
