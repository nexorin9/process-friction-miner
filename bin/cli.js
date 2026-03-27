#!/usr/bin/env node

/**
 * 制度执行摩擦系数挖掘器 - Node.js CLI
 * 调用 Python 核心引擎实现流程挖掘与摩擦分析
 */

const { Command } = require('commander');
const { execa } = require('execa');
const ora = require('ora');
const chalk = require('chalk');
const path = require('path');
const fs = require('fs');

const program = new Command();

// 获取 Python 解释器路径
function getPythonCmd() {
  return process.platform === 'win32' ? 'python' : 'python3';
}

// 获取项目根目录
function getProjectRoot() {
  return path.resolve(__dirname, '..');
}

// 调用 Python 模块
async function runPythonModule(moduleName, args, options = {}) {
  const pythonCmd = getPythonCmd();

  try {
    const result = await execa(pythonCmd, ['-m', moduleName, ...args], {
      cwd: getProjectRoot(),
      stdio: options.stdio || 'inherit',
      ...options
    });
    return result;
  } catch (error) {
    if (error.stdout) console.log(error.stdout);
    if (error.stderr) console.error(error.stderr);
    throw error;
  }
}

program
  .name('pfm')
  .description('制度执行摩擦系数挖掘器 - CLI\n用流程挖掘对比制度文档与HIS实际执行轨迹')
  .version('0.1.0');

// analyze 命令 - 分析事件日志
program
  .command('analyze')
  .description('分析事件日志，计算摩擦系数')
  .requiredOption('-e, --event-log <path>', 'HIS事件日志 CSV 文件路径')
  .option('-p, --process-def <path>', '制度流程定义 YAML 文件路径')
  .option('-d, --department <name>', '科室列名', 'department')
  .option('-o, --output <dir>', '输出目录', 'output')
  .option('-f, --format <format>', '报告格式', 'json')
  .action(async (options) => {
    const spinner = ora(chalk.cyan('开始分析事件日志...')).start();

    try {
      // 检查事件日志文件是否存在
      if (!fs.existsSync(options.eventLog)) {
        spinner.fail(chalk.red(`事件日志文件不存在: ${options.eventLog}`));
        process.exit(1);
      }

      // 检查进程定义文件（如果提供）
      if (options.processDef && !fs.existsSync(options.processDef)) {
        spinner.fail(chalk.red(`制度流程定义文件不存在: ${options.processDef}`));
        process.exit(1);
      }

      spinner.text = chalk.cyan('加载事件日志...');
      await new Promise(r => setTimeout(r, 500)); // 短暂延迟以便看到进度

      // 构建 Python CLI 参数
      const args = [
        'analyze',
        '--event-log', options.eventLog,
        '--department', options.department,
        '--output', options.output,
        '--format', options.format
      ];

      if (options.processDef) {
        args.push('--process-def', options.processDef);
      }

      spinner.text = chalk.cyan('执行流程挖掘与摩擦分析...');

      await runPythonModule('src.cli', args);

      spinner.succeed(chalk.green('分析完成!'));

      console.log(chalk.bold('\n输出文件:'));
      console.log(chalk.gray(`  - 摩擦系数报告: ${options.output}/friction_report.${options.format}`));
      console.log(chalk.gray(`  - 科室摩擦系数: ${options.output}/department_friction.csv`));
      console.log(chalk.gray(`  - 摩擦系数直方图: ${options.output}/friction_histogram.png`));

    } catch (error) {
      spinner.fail(chalk.red('分析失败'));
      console.error(chalk.red(`错误: ${error.message}`));
      process.exit(1);
    }
  });

// visualize 命令 - 生成可视化图表
program
  .command('visualize')
  .description('生成摩擦系数可视化图表')
  .requiredOption('-e, --event-log <path>', 'HIS事件日志 CSV 文件路径')
  .option('-o, --output <path>', '输出路径', 'output/heatmap.png')
  .option('-d, --department <name>', '科室列名', 'department')
  .action(async (options) => {
    const spinner = ora(chalk.cyan('开始生成可视化...')).start();

    try {
      if (!fs.existsSync(options.eventLog)) {
        spinner.fail(chalk.red(`事件日志文件不存在: ${options.eventLog}`));
        process.exit(1);
      }

      spinner.text = chalk.cyan('生成摩擦系数热力图...');

      const args = [
        'visualize',
        '--event-log', options.eventLog,
        '--output', options.output,
        '--department', options.department
      ];

      await runPythonModule('src.cli', args);

      spinner.succeed(chalk.green('可视化生成完成!'));
      console.log(chalk.bold('\n输出文件:'));
      console.log(chalk.gray(`  - 热力图: ${options.output}`));

    } catch (error) {
      spinner.fail(chalk.red('可视化生成失败'));
      console.error(chalk.red(`错误: ${error.message}`));
      process.exit(1);
    }
  });

// detect 命令 - 检测违规路径
program
  .command('detect')
  .description('检测违规路径')
  .requiredOption('-e, --event-log <path>', 'HIS事件日志 CSV 文件路径')
  .option('-o, --output <path>', '违规路径输出文件', 'output/violations.csv')
  .action(async (options) => {
    const spinner = ora(chalk.cyan('开始检测违规路径...')).start();

    try {
      if (!fs.existsSync(options.eventLog)) {
        spinner.fail(chalk.red(`事件日志文件不存在: ${options.eventLog}`));
        process.exit(1);
      }

      spinner.text = chalk.cyan('分析事件序列，识别违规模式...');

      const args = [
        'detect',
        '--event-log', options.eventLog,
        '--output', options.output
      ];

      await runPythonModule('src.cli', args);

      spinner.succeed(chalk.green('违规检测完成!'));
      console.log(chalk.bold('\n输出文件:'));
      console.log(chalk.gray(`  - 违规记录: ${options.output}`));

    } catch (error) {
      spinner.fail(chalk.red('违规检测失败'));
      console.error(chalk.red(`错误: ${error.message}`));
      process.exit(1);
    }
  });

// report 命令 - 生成 LLM 叙述性报告
program
  .command('report')
  .description('生成 LLM 叙述性分析报告')
  .requiredOption('-r, --report <path>', '摩擦系数报告 JSON 文件路径')
  .option('-o, --output <path>', '分析报告输出路径', 'output/analysis_report.md')
  .option('--llm-endpoint <url>', 'LLM API 端点')
  .option('--api-key <key>', 'LLM API 密钥')
  .action(async (options) => {
    const spinner = ora(chalk.cyan('开始生成分析报告...')).start();

    try {
      if (!fs.existsSync(options.report)) {
        spinner.fail(chalk.red(`报告文件不存在: ${options.report}`));
        process.exit(1);
      }

      spinner.text = chalk.cyan('调用 LLM 生成叙述性报告...');

      const args = [
        'report',
        '--report', options.report,
        '--output', options.output
      ];

      if (options.llmEndpoint) {
        args.push('--llm-endpoint', options.llmEndpoint);
      }
      if (options.apiKey) {
        args.push('--api-key', options.apiKey);
      }

      await runPythonModule('src.cli', args);

      spinner.succeed(chalk.green('报告生成完成!'));
      console.log(chalk.bold('\n输出文件:'));
      console.log(chalk.gray(`  - 分析报告: ${options.output}`));

    } catch (error) {
      spinner.fail(chalk.red('报告生成失败'));
      console.error(chalk.red(`错误: ${error.message}`));
      process.exit(1);
    }
  });

// 生成模拟数据命令
program
  .command('generate')
  .description('生成模拟 HIS 事件日志')
  .option('-o, --output <dir>', '输出目录', 'data')
  .option('-n, --num-cases <number>', '生成病例数量', '100')
  .option('-f, --friction <level>', '摩擦程度 (low/medium/high)', 'medium')
  .action(async (options) => {
    const spinner = ora(chalk.cyan('开始生成模拟数据...')).start();

    try {
      spinner.text = chalk.cyan(`生成 ${options.numCases} 个病例的模拟数据...`);

      const args = [
        '--output', options.output,
        '--num-cases', options.numCases,
        '--friction', options.friction
      ];

      await runPythonModule('src.data.his_event_generator', args);

      spinner.succeed(chalk.green('模拟数据生成完成!'));
      console.log(chalk.bold('\n输出文件:'));
      console.log(chalk.gray(`  - 事件日志: ${options.output}/sample_event_log.csv`));

    } catch (error) {
      spinner.fail(chalk.red('数据生成失败'));
      console.error(chalk.red(`错误: ${error.message}`));
      process.exit(1);
    }
  });

// 帮助信息
program
  .on('--help', () => {
    console.log(chalk.bold('\n示例用法:'));
    console.log(chalk.gray('  # 分析事件日志'));
    console.log(chalk.white('  pfm analyze -e data/events.csv -p data/standard_process.yaml'));
    console.log(chalk.gray('\n  # 生成可视化'));
    console.log(chalk.white('  pfm visualize -e data/events.csv'));
    console.log(chalk.gray('\n  # 检测违规路径'));
    console.log(chalk.white('  pfm detect -e data/events.csv'));
    console.log(chalk.gray('\n  # 生成模拟数据'));
    console.log(chalk.white('  pfm generate -n 100 -f medium'));
    console.log(chalk.gray('\n  # 查看帮助'));
    console.log(chalk.white('  pfm --help'));
  });

program.parse(process.argv);
