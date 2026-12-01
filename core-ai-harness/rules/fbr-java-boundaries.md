---
name: fbr-java-boundaries
description: "仅 FBR/core-ng：框架映射、独立 interface DTO、命名与校验注册边界"
category: architecture
---

# FBR / core-ng Java 边界规范

仅适用于启用 FBR profile 或明确采用本节约定的 FBR/core-ng 项目。源于 Influence 迁移会话确认的目标约束；其他 core-ng 项目/版本须先核实支持能力及本地规范。安装了本文件不表示所有项目都启用这些约定；通用 Spring 等项目不强制使用本节命名或结构。

## F1. 使用已有 Mongo 实体映射

- 参考目标项目现有领域类（本会话为 `app.aimarketingintegration.domain.Agent`），用 `@Collection`、`@Id`、`@Field` 和 `MongoCollection<T>` 处理 BSON 映射。
- 不为普通实体另写 `Document.parse(JSON.toJSON(...))`、自定义 BSON parser 或 raw driver 包装层。框架确有能力缺口时先给出依据、限制及方案。
- Service 可按现有惯例直接注入 `MongoCollection<Domain>`，不强制引入 `Repository interface + implementation`。WebServiceImpl 仍通过 Service，不能越层直连 Mongo。

## F2. interface 模块独立

- AM interface 不依赖 integration interface，也不为复用相同 DTO/枚举新增跨 interface 的 Gradle 依赖。
- 各自定义契约类型，在 AM 实现模块做显式字段/枚举映射。同一 interface 内真正共用的 DTO 可以复用；不共用的结构用 typed 内部 DTO，不能因此共享跨服务实体。

## F3. DTO、枚举和领域命名遵循目标约定

- AM interface 业务 DTO/枚举使用 `AJAXView` 后缀，integration interface 业务 DTO/枚举使用 `View` 后缀；保留已有 Request/Response 包络命名，不机械改名所有接口类。
- domain 类不用 `Entity` 后缀；业务 Service 放既有 `influence.service` 等包，不额外造 `module.setup` 层级。
- 内部业务 Command 按职责命名，放内部模块，不伪装成 HTTP Request 或为了后缀规则放进 interface。

## F4. 按真实框架能力设计契约

- 本会话目标 interface 不使用 DTO 继承、`Map<String, Object>` / `Object` 参数；使用组合与明确类型的内部类，完整表达嵌套结构。
- 不从 Java 能编译推断框架能发现、校验和序列化；核实支持范围与必要的 bean 注册。
- 默认值/规范化在 AM 边界按只读输入构造目标；integration 内部仍负责本层入口需要的业务校验，不能假设所有调用方都经过 AM。

## F5. 区分 DTO 校验与传输边界

- HTTP DTO 的幂等键等必填字段按已验证支持使用 `@NotNull @NotBlank`，替代同一路径的重复 empty check。
- AM 幂等键来自 header 时，在 header 边界校验；不为使用注解而给 body 加无用必填字段。
- 普通 Service/内部 Command 没有自动 bean validation 保证；保留或补齐实际可达路径上的参数保护。
- 核实 core-ng 默认校验错误与 AM 契约的状态码差异；在统一异常处理器按既定错误体处理（本会话对外要求 422），不能只加注解就宣称错误契约等价。

## F6. 注册集中且完整

- 将 Influence 的 Mongo 实体集中注册在 `registerInfluenceCollections` 等既有业务方法，核对 `@Collection`、`MongoCollection<T>` 注入和注册清单一致。
- 只集中相关 Mongo 注册，不把所有 HTTP bean/client 注册都塞进去。删除空 Module 前检查 load、绑定和引用；保留实际承担注册的业务 Module。

## F7. 优先复用组织已有服务

- 图片上传/托管先查已注册的 `file-service` client；AI 调用先查 FBR 的 core-ai Agent 用法。用户选定 core-ai 后，不能因源系统使用 OpenAI SDK 就新接直连方案。
- 对比原 prompt/schema、资源身份和返回契约，复用服务名称不等于行为已等价。截图、缩放、裁剪等未实现项分别记录 TODO 与结果差异。
- Job 并发、typed union 和 readiness 的分批范围按本任务批准设计执行；不能把本会话采用 Mongo、单集合或暂缓 readiness 推广成所有 FBR 任务的固定方案。
