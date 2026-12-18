---
name: godot-resources
description: 用 Godot 4 Resource 建模、复制和加载 .tres/.res 配置，不处理玩家存档。
---

# Godot 4.x 数据资源

先核对小版本，示例以 4.7 为准。用 `Resource` 存物品、属性、对白、敌人与关卡配置。玩家存档、节点结构和 C# 实现分别按项目流程或可用的 `save-systems`、`godot-nodes-scenes`、`godot-csharp` 处理。

## 定义与使用

```gdscript
# item.gd
extends Resource
class_name ItemResource

@export var id: StringName = &""
@export var display_name: String = "Item"
@export_multiline var description: String = ""
@export var icon: Texture2D
@export var max_stack: int = 99
@export var value: int = 0
```

用 `class_name` 注册可选类型，`@export` 暴露字段。在 FileSystem 新建文本 `.tres` 或二进制 `.res`，用 Inspector 编辑并回读。节点通过 `@export var data: ItemResource` 或 `@export var loot: Array[ItemResource] = []` 引用。数据与行为分开，场景用 `PackedScene`，不序列化活动节点。用 ID 或查表打断循环引用。

## 加载、复制与保存

- 常量路径用 `preload` 随脚本加载。动态路径先用 `ResourceLoader.exists(path)`，再 `load(path)` 或 `ResourceLoader.load(path)`，核实结果与类型。
- 同一资源通常共享引用。修改个体状态前 `template.duplicate(true)`。4.7 中此操作复制嵌套集合与内嵌子资源，独立文件子资源仍共享。需要全部复制时核对版本与资源属性，用 `template.duplicate_deep(Resource.DEEP_DUPLICATE_ALL)`，验证原件不变。
- 导出后写运行配置用 `ResourceSaver.save(cfg, "user://config.tres")`，检查返回码与回读结果。勿依赖 `res://` 可写。`.tres` 及任何随包资源均不得存放密码、令牌、密钥等秘密。
- 大资源优先异步加载。核对请求结果，`THREAD_LOAD_FAILED` 或 `THREAD_LOAD_INVALID_RESOURCE` 停止轮询并结束进度提示、报告错误，只有 `THREAD_LOAD_LOADED` 才取一次结果。线程加载、场景独立副本、`@tool`、自定义加载与保存、UID 或注册表查[资源示例](references/resource-patterns.md)。
