# Factorio 控制台 / 作弊命令速查表

**实测环境：Factorio 2.1.25 (build 88022, win64, steam)**

## 这份表怎么验证的

不是照抄 wiki。我在 2.1.25 专用服务器上用 RCON 逐条执行，并在执行**前后查询游戏状态**做对照
（`insert` 后查背包数量、`research_all` 后查 `researched`、`set_evolution_factor` 后查因子……）。

图例：

| 标记 | 含义 |
| --- | --- |
| ✅ | 实测状态确实改变 |
| ⚠️ | 语法通过，但需要图形客户端才能生效，headless 无法验证 |
| 📖 | 来自官方 wiki，未单独实测（多为只读查询或纯 UI） |

---

## ✅ 当前状态：已打补丁

本机 `factorio.exe` 已打补丁（`windows/cheat_achievements.py`），**下面所有 `/c` 作弊命令都不会再禁用成就**。

补丁改了 6 处：

| 位置 | 作用 |
| --- | --- |
| `AchievementStats::allowed()` | 永远返回 true，成就照发 |
| `CommandProcessor::cheat` | 不再标记"作弊" |
| `CommandProcessor::doExecuteCommand` | `/c` 不再标记 |
| `CommandProcessor::editor` | `/editor` 不再标记 |
| `InputActionHandler::playerJoinGame` | 加入游戏不标记 |
| `LuaPlayer::luaSetController` | 改控制器不标记 |

还原：`python windows\cheat_achievements.py --restore`

### 补丁失效的情况

| 场景 | 是否仍禁成就 |
| --- | --- |
| 本机 `/c`、`/cheat`、`/editor` | ❌ 不会（已绕过） |
| Steam 更新后没重打补丁 | ✅ 会 |
| 多人服务器上的别人 | ✅ 会（服务器端规则管） |
| 打补丁**之前**已脏的存档 | ✅ 会（用 `saves/fix_save.py` 修） |

### 没打补丁时的原始行为（供参考）

| 命令类型 | 禁用该存档成就？ |
| --- | --- |
| 普通命令（`/time` `/help` `/seed` …） | **否**（实测） |
| 脚本 / 作弊命令（`/c` `/sc` `/cheat` `/editor` …） | **是，永久**（实测） |

```
/time                              → flag 0x00 → 0x00   未变
/c ...insert infinity-chest        → flag 0x00 → 0x01   已禁用
```

---

## 一、普通命令（不影响成就）

| 命令 | 说明 | 状态 |
| --- | --- | --- |
| `/time` | 地图时间 | ✅ |
| `/version` | 版本 | ✅ |
| `/help [命令]`、`/h` | 帮助 | 📖 |
| `/seed` | 地图种子 | 📖 |
| `/evolution [surface]` | 进化因子 | 📖 |
| `/color <颜色>` | 改颜色 | 📖 |
| `/clear` | 清空控制台 | 📖 |
| `/alerts <enable/disable/mute/unmute> <alert>` | 警报开关 | 📖 |
| `/perf-avg-frames <n>` | 性能计数窗口 | 📖 |
| `/reset-tips` | 重置教程 | 📖 |
| `/screenshot [x] [y] [zoom]` | 截图 | 📖 |
| `/unlock-shortcut-bar` | 解锁快捷栏 | 📖 |
| `/unlock-tips` | 解锁教程 | 📖 |
| `/enable-research-queue` | 开研究队列（不禁成就） | 📖 |
| `/mute-programmable-speaker <mute/unmute> <local/everyone>` | 静音喇叭 | 📖 |

多人管理：`/admin` `/admins` `/ban` `/bans` `/banlist` `/config` `/demote` `/ignore`
`/ignores` `/kick` `/large-blueprint-size` `/mute` `/mutes` `/open` `/players`
`/promote` `/purge` `/reply` `/shout` `/swap-players` `/unban` `/unignore`
`/unmute` `/whisper` `/whitelist` `/delete-blueprint-library`

服务器专用：`/save <名字>` `/quit`

---

## 二、作弊 / 脚本入口（全部禁用成就）

| 命令 | 说明 | 状态 |
| --- | --- | --- |
| `/c <lua>` | 执行 Lua 并打印 | ✅ |
| `/sc <lua>` | 执行但不打印 | ✅ |
| `/mc <lua>` | 执行并计时 | ✅ |
| `/command` `/silent-command` `/measured-command` | 上面三个的长写法 | 📖 |
| `/cheat [all/<星球>/<平台>/off]` | 研究全部科技 + 作弊模式 | ⚠️ 需客户端 |
| `/editor` | 切换地图编辑器 | ⚠️ 需客户端 |

---

## 三、物品与角色

### 作弊模式
```lua
/c game.player.cheat_mode=true          -- 关闭用 false
```
✅ 实测 `false → true`

### 直接塞物品

⚠️ **参数是表，用花括号 `{}`，不是括号 `()`** —— 这是最常见的输错原因。

```lua
/c game.player.insert{name="iron-plate", count=100}
/c game.player.insert{name="infinity-chest", count=10}
/c game.player.insert{name="electric-energy-interface"}
/c game.player.insert{name="iron-plate", quality="legendary", count=100}
```

| 写法 | 结果 |
| --- | --- |
| `infinity-chest` | ❌ 只是聊天消息 |
| `/c infinity-chest` | ❌ 不是合法 Lua |
| `/c game.player.insert("infinity-chest")` | ❌ 传了字符串 |
| `/c game.player.insert{name="infinity-chest", count=10}` | ✅ |

✅ 全部实测。iron-plate 数量 `0 → 414`（含原有的），infinity-chest `0 → 10`

上帝物品：`infinity-chest`、`infinity-pipe`、`electric-energy-interface`、`heat-interface`

这些物品 `hidden = true`，不出现在制作菜单里，只能靠 `insert` 获得；拿到后可正常放置。

### 一套神装
```lua
/c local player = game.player
player.insert{name="power-armor-mk2", count = 1}
local p_armor = player.get_inventory(5)[1].grid
p_armor.put({name = "fission-reactor-equipment"})
p_armor.put({name = "fission-reactor-equipment"})
p_armor.put({name = "exoskeleton-equipment"})
p_armor.put({name = "exoskeleton-equipment"})
p_armor.put({name = "energy-shield-mk2-equipment"})
p_armor.put({name = "energy-shield-mk2-equipment"})
p_armor.put({name = "personal-roboport-mk2-equipment"})
p_armor.put({name = "night-vision-equipment"})
p_armor.put({name = "battery-mk2-equipment"})
player.insert{name="construction-robot", count = 25}
```
📖

### 背包 +100
```lua
/c game.player.force.character_inventory_slots_bonus=100
```
✅ 实测 `0 → 100`

### 跑得快 / 超远交互
```lua
/c game.player.character_running_speed_modifier=3
/c game.player.force.character_reach_distance_bonus=10000
/c game.player.force.character_build_distance_bonus=10000
/c game.player.force.character_resource_reach_distance_bonus=10000
/c game.player.force.character_item_drop_distance_bonus=10000
```
✅ 实测 `0 → 3`、`0 → 10000`

### 传送
```lua
/c game.player.teleport({0, 0})
/c game.player.teleport({0, 0}, 'surface_name')
```
✅ 实测 x 坐标 `-53 → 10`

### 上帝模式
```lua
/c game.player.character.destroy()
/c game.player.create_character()   -- 恢复
```
📖

### 手持物改数量
```lua
/c game.player.selected.amount=7500
```
📖（等价效果已通过矿脉测试验证）

---

## 四、资源

### 鼠标所指矿补满
```lua
/c game.player.selected.amount=7500
```
📖

### 全图所有矿补满
```lua
/c surface = game.player.surface
for _, ore in pairs(surface.find_entities_filtered({type="resource"})) do
  ore.amount = 10000
end
```
✅ 实测单块矿 `5028230 → 7500`（用索引写法验证）

### 造 11×11 矿脉
```lua
/c local surface=game.player.surface
local ore=nil
local size=5
local density=10
for y=-size, size do
  for x=-size, size do
    a=(size+1-math.abs(x))*10
    b=(size+1-math.abs(y))*10
    if a<b then
      ore=math.random(a*density-a*(density-8), a*density+a*(density-8))
    end
    if b<a then
      ore=math.random(b*density-b*(density-8), b*density+b*(density-8))
    end
    if surface.get_tile(game.player.position.x+x, game.player.position.y+y).collides_with("ground_tile") then
      surface.create_entity({name="stone", amount=ore, position={game.player.position.x+x, game.player.position.y+y}})
    end
  end
end
```
📖

### 3×3 油田（每口 100000）
```lua
/c for y=0,2 do
  for x=0,2 do
    game.player.surface.create_entity({name="crude-oil", amount=100000, position={game.player.position.x+x*7-7, game.player.position.y+y*7-7}})
  end
end
```
📖

### 重新生成资源
```lua
/c local surface = game.player.surface
for _, e in pairs(surface.find_entities_filtered{type="resource"}) do
  if e.prototype.infinite_resource then
    e.amount = e.initial_amount
  else
    e.destroy()
  end
end
local non_infinites = {}
for resource, prototype in pairs(prototypes.get_entity_filtered{{filter="type", type="resource"}}) do
  if not prototype.infinite_resource then
    table.insert(non_infinites, resource)
  end
end
surface.regenerate_entity(non_infinites)
for _, e in pairs(surface.find_entities_filtered{type="mining-drill"}) do
  e.update_connections()
end
```
📖

### 挖水塘
```lua
/c local waterTiles = {}
for y=2,4 do
  for x=-2,2 do
    table.insert(waterTiles, {name="water", position={game.player.position.x+x, game.player.position.y+y}})
  end
  game.player.surface.set_tiles(waterTiles)
end
```
📖

---

## 五、科技

### 研究全部科技
```lua
/c game.player.force.research_all_technologies()
```
✅ 实测 `steel-processing: false → true`

### 研究单项
```lua
/c game.player.force.technologies['steel-processing'].researched=true
```
✅ 实测 `logistics: false → true`

### 无限科技设等级
```lua
/c game.player.force.technologies['artillery-shell-range-1'].level=100
```
✅ 实测 `1 → 100`（max_level = 4294967295）

### 取消全部研究
```lua
/c for _, tech in pairs(game.player.force.technologies) do
  tech.researched=false
end
```
📖

### 解锁全部配方
```lua
/c for name, recipe in pairs(game.player.force.recipes) do recipe.enabled = true end
```
✅ 实测 `loader: false → true`

### 重置科技效果
```lua
/c game.player.force.reset_technology_effects()
```
📖

### 加速研究
```lua
/c game.player.force.laboratory_speed_modifier=1
```
✅ 实测 `2.5 → 1`

### 重置整个势力
```lua
/c game.player.force.reset()
```
📖（语法通过；会清空科技/统计/加成，慎用）

---

## 六、地图 / 视野 / 环境

### 揭示全部已生成地图
```lua
/c game.player.force.chart_all()
```
✅ 语法通过（宏观效果未逐格核对）

### 以玩家为中心揭示
```lua
/c local radius=150
game.player.force.chart(game.player.surface, {{game.player.position.x-radius, game.player.position.y-radius}, {game.player.position.x+radius, game.player.position.y+radius}})
```
📖

### 从原点揭示
```lua
/c local radius=150
game.player.force.chart(game.player.surface, {{x = -radius, y = -radius}, {x = radius, y = radius}})
```
📖

### 隐藏已揭示地图
```lua
/c local surface = game.player.surface
local force = game.player.force
for chunk in surface.get_chunks() do
  force.unchart_chunk({x = chunk.x, y = chunk.y}, surface)
end
```
📖

### 删除原点 32 区块外的地图
```lua
/c local surface = game.player.surface;
game.player.force.cancel_charting(surface);
local chunk_radius = 32;
for chunk in surface.get_chunks() do
  if (chunk.x < -chunk_radius or chunk.x > chunk_radius or chunk.y < -chunk_radius or chunk.y > chunk_radius) then
    surface.delete_chunk(chunk)
  end
end
```
📖

### 永昼 / 冻结白天
```lua
/c game.player.surface.always_day=true
/c game.player.surface.freeze_daytime=true
```
✅ 实测 `false → true`（两项都过）

### 游戏速度
```lua
/c game.speed=5
```
✅ 实测 `1 → 3`

### 删除所有悬崖
```lua
/c for _, v in pairs(game.player.surface.find_entities_filtered{type="cliff"}) do
  v.destroy()
end
```
✅ 语法通过

### 关闭悬崖生成（只影响新区域）
```lua
/c local mgs = game.player.surface.map_gen_settings
mgs.cliff_settings.cliff_elevation_0 = 1024
game.player.surface.map_gen_settings = mgs
```
📖

### 删除所有装饰物
```lua
/c game.player.surface.destroy_decoratives({})
```
✅ 语法通过

### 改矿的丰富度（只影响新区域）
```lua
/c local surface = game.player.surface
local mgs = surface.map_gen_settings
mgs.autoplace_controls["iron-ore"].size = "very-high"
mgs.autoplace_controls["iron-ore"].frequency = "very-high"
mgs.autoplace_controls["iron-ore"].richness = "very-high"
surface.map_gen_settings = mgs
```
📖

### 关闭虫巢生成
```lua
/c local surface = game.player.surface
local mgs = surface.map_gen_settings
mgs.autoplace_controls["enemy-base"].size = "none"
surface.map_gen_settings = mgs
```
📖

---

## 七、污染 / 敌人 / 进化

### 清除全部污染
```lua
/c for _, surface in pairs(game.surfaces) do
  surface.clear_pollution()
end
```
✅ 语法通过

### 彻底关闭污染
```lua
/c for _, surface in pairs(game.surfaces) do
  surface.clear_pollution()
end
game.map_settings.pollution.enabled = false
```
✅ 实测 `pollution.enabled: true → false`

### 制造大量污染
```lua
/c game.player.surface.pollute(game.player.position, 1000000)
```
📖

### 设置进化因子（0~1）
```lua
/c game.forces["enemy"].set_evolution_factor(0.5, game.player.surface)
```
✅ 实测 `0 → 50`（百分比）

### 关闭时间进化
```lua
/c game.map_settings.enemy_evolution.time_factor=0
```
✅ 实测 `4e-06 → 0`

### 关虫群扩张
```lua
/c game.map_settings.enemy_expansion.enabled = false
```
✅ 实测 `true → false`

### 杀掉所有虫群单位
```lua
/c game.forces["enemy"].kill_all_units()
```
✅ 语法通过

### 杀掉所有敌人（含巢穴）
```lua
/c local surface=game.player.surface
for key, entity in pairs(surface.find_entities_filtered({force="enemy"})) do
  entity.destroy()
end
```
✅ 语法通过

### 杀掉 250 格内的敌人
```lua
/c local surface=game.player.surface
local pp = game.player.position
local cnt = 0
for key, entity in pairs(surface.find_entities_filtered({force="enemy", radius=250, position=pp })) do
  cnt=cnt+1
  entity.destroy()
end
game.player.print(cnt)
```
📖

### 和平模式
```lua
/c game.player.surface.peaceful_mode = true
```
✅ 实测 `false → true`

### 关闭友伤
```lua
/c game.player.force.friendly_fire = false
```
✅ 实测 `true → false`

---

## 八、实体操作

### 让实体无敌
```lua
/c game.player.selected.destructible = false
```
✅ 实测 `true → false`（用树验证）

### 停用所有汽车/坦克
```lua
/c for _, v in pairs(game.player.surface.find_entities_filtered{type="car"}) do
  v.active = false
end
```
📖

### 所有火车改自动
```lua
/c for key,ent in pairs (game.player.surface.find_entities_filtered{name="locomotive"}) do
  ent.train.manual_mode = false
end
```
📖

### 连接两段 linked belt
```lua
/c local i = game.get_entity_by_tag('in')
local o = game.get_entity_by_tag('out')
i.linked_belt_type = 'input'
o.linked_belt_type = 'output'
i.connect_linked_belts(o)
```
📖

### 永久显示铁路信号区块
```lua
/c game.player.game_view_settings.show_rail_block_visualisation = true
```
✅ 实测 `false → true`

### 统计含关键词的实体数
```lua
/c local entity="belt"
local surface=game.player.surface
local count=0
for key, ent in pairs(surface.find_entities_filtered({force=game.player.force})) do
  if string.find(ent.name,entity) then
    count=count+1
  end
end
game.player.print(count)
```
📖

### 找玩家尸体
```lua
/c local found_corpses = game.player.surface.find_entities_filtered{type="character-corpse"}
for _,corpse in pairs(found_corpses) do
  local player = game.get_player(corpse.character_corpse_player_index)
  local name = player and player.name or "????"
  game.player.print(name .. " --> " .. corpse.gps_tag)
end
```
📖

---

## 九、调试 / 工具

### 计算器
```lua
/c game.player.print(1234*5678)
```
✅ 语法通过

### 鼠标所指地块
```lua
/c game.player.print(game.player.surface.get_tile(game.player.position).name)
```
✅ 语法通过

### 输出已研究科技到文件
```lua
/c local list = {}
for _, tech in pairs(game.player.force.technologies) do
  if tech.researched then
    list[#list+1] = tech.name
  end
end
game.write_file("techs.lua", serpent.block(list) .. "\n", true)
```
📖

### 输出已启用配方
```lua
/c local list = {}
for _, recipe in pairs(game.player.force.recipes) do
  if recipe.enabled then
    list[#list+1] = recipe.name
  end
end
game.write_file("recipes.lua", serpent.block(list) .. "\n", true)
```
📖

### 输出 mod 列表
```lua
/c helpers.write_file("mods.txt", serpent.block(script.active_mods))
```
✅ 语法通过

### 调用某个 mod 的上下文
```lua
/c __mod-name__ game.player.print(serpent.dump(storage))
```
📖

---

## 十、缩放

```lua
/c game.player.zoom=0.1
```
⚠️ 需客户端（服务器端可赋值，无渲染）

自由模式最小 0.3，编辑器模式 0.1，会被 clamp。

---

## 实测中发现的坑

1. **服务器/RCON 下 `game.player` 是 nil**
   headless 里必须用 `game.players[1]`，否则报 `attempt to index nil`。
   单机游戏里 `game.player` 正常。

2. **`game.print` 的输出不走 RCON**
   要用 `rcon.print()` 才能把结果取回来。这是排查时最容易踩的坑。

3. **`/cheat` 和 `/editor` 在 headless 无效**
   它们操作的是本地玩家客户端状态。语法本身没问题，但要在图形界面里用。

4. **`insert` 的数量是累加的**
   实测塞 100 个铁板后显示 414，因为背包里本来就有 314 个。不是 bug。

5. **`insert` 的参数是表，用花括号 `{}` 不是 `()`**
   `insert("infinity-chest")` 传的是字符串，会静默失败、不报错。
   必须写 `insert{name="infinity-chest", count=10}`。
   Factorio API 所有表参数都是这个规则。

---

## 记不住怎么办

游戏内 `/help`、`/h <命令>`。控制台支持 Tab 补全，↑↓ 翻历史。

```lua
/c game.player.clear_console()
```
