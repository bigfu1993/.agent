# 切图方式与 9-slice

若目标项目维护 `config/slice-rules.yaml`，先核对实际规则。无覆盖时按下表选择。

| 组件 | 方式 |
| --- | --- |
| Button、Frame、Popup、Panel、Progress | `9-slice` |
| Card、Badge、Character、NPC、Decoration、Background | `full` |
| Icon、Currency | `1:1` |
| 可重复纹理 | `tile` |

```yaml
slice:
  type: 9-slice
  margins: [left, right, top, bottom]
```

边距非负，`left + right < width` 且 `top + bottom < height`。不得烘焙文字。按实际目标尺寸人工预览，确保四角和描边在拉伸区外。核实项目工具能否保存和校验边距，不假设会推断拉伸区。
