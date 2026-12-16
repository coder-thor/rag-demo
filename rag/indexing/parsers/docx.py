"""docx 直接读 XML。标题和正文是 text，表格是 table，嵌图是 picture。"""

import html
from dataclasses import dataclass
from pathlib import Path

from docx import Document
from docx.oxml.ns import qn
from docx.table import Table
from docx.text.paragraph import Paragraph
from openai import AsyncOpenAI

from rag.config import Settings
from rag.indexing.parsers.base import Block
from rag.indexing.parsers.vision import DIAGRAM_PROMPT, describe, png_or_skip
from rag.logger import log_line


class DocxParser:
    cached = True

    def __init__(self, settings: Settings, client: AsyncOpenAI) -> None:
        self._settings = settings
        self._client = client

    async def parse(self, path: Path) -> list[Block]:
        document = Document(str(path))
        # 这个实例里我们等会一定会访问它的 document.element.body.xml
        blocks: list[Block] = []
        # { text: "套餐", colspan: 1, xxx }
        for item in self._iter_body(document):
            if isinstance(item, Paragraph):
                # ... 展开运算符， [] , 后面会返回一个新的数组 extend 就代表会把这个新数组的所有成员全部追加到 blocks 的后面 blocks = [...blocks, ...新数组]
                # _paragraph_blocks会把一篇段落拆成多个块
                blocks.extend(await self._paragraph_blocks(item))
            else:
                # rowspan表示一个格子在垂直方向占了多少行
                # colspan来一个格子在水平方向占了多少列
                # 合并单元格
                # ┌─────────┬──────────┬──────────┐
                # │ 套餐    │ 可用性承诺           │
                # │         ├──────────┼──────────┤
                # │         │ 月度     │ 赔付比例 │
                # ├─────────┼──────────┼──────────┤
                # │ 专业版  │ 99.9%    │ 10%      │
                # └─────────┴──────────┴──────────┘
                table = self._table_block(item)
                if table is not None:
                    blocks.append(table) # append 就等于其他语言的 push, 
        return blocks

    def _iter_body(self, document):
        """按文档顺序交出段落和表格。

        document.paragraphs 和 document.tables 是两个分开的列表，直接遍历会把表格全部堆到文末。
        """
        for child in document.element.body.iterchildren():
            if child.tag == qn("w:p"):
        # <w:p>
        #   <w:r>
        #     <w:t>套餐</w:t>
        #   </w:r>
        # </w:p>
                log_line("docx --- 正文节点 段落 w:p")
                # 将对应的数据转成对应的对象 { text: "套餐", colspan: 1, xxx }
                yield Paragraph(child, document)
            elif child.tag == qn("w:tbl"):
                log_line("docx --- 正文节点 表格 w:tbl")
                yield Table(child, document)

    async def _paragraph_blocks(self, paragraph: Paragraph) -> list[Block]:
        blocks: list[Block] = []
        # { text: "套餐", colspan: 1, xxx }
        # 把段落丢进去如果这个段落是标题的话， heading 就有值， 否则就是none
        heading = self._heading(paragraph) # 把段落给传进去
        text = paragraph.text.strip() # 取段落内容
        images = self._paragraph_images(paragraph) # 解构图片： 小图标会被直接剔除， 其他的图片会被作为数组丢出来
        log_line(f"docx --- 段落 样式={self._style_name(paragraph)} 文本={text[:40]} 图片={len(images)}")
        if heading:
            blocks.append(Block("text", heading))
        elif text:
            blocks.append(Block("text", text))
        for blob in images:
            log_line(f"docx --- 调用 {self._settings.vision_model} 描述图片 {len(blob)} 字节")
            description = await describe(self._client, self._settings.vision_model, DIAGRAM_PROMPT, blob)
            blocks.append(Block("picture", f"图：{description}"))
        return blocks

    def _style_name(self, paragraph: Paragraph) -> str:
        style = paragraph.style # 一级标题 二级标题 heading 1 
        return style.name if style is not None else ""

    def _heading(self, paragraph: Paragraph) -> str | None:
        name = self._style_name(paragraph) # heading1 标题 1
        for prefix in ("Heading ", "标题 "):
            if not name.startswith(prefix):
                continue
            # 是heading开头 代表是标题
            level = name[len(prefix) :].strip()
            if level.isdigit():
                return "#" * min(int(level), 6) + " " + paragraph.text.strip()
        return None

    def _paragraph_images(self, paragraph: Paragraph) -> list[bytes]:
        images: list[bytes] = []
        # a:blip 基本上等于是 html 的 img            <a:blip r:embed="rId9"/>
        for blip in paragraph._element.iter(qn("a:blip")):
            embed = blip.get(qn("r:embed")) # 类似html的img的src属性
            if not embed:
                continue
            # related_parts: 他是所有相关的文件清单都在 realated_parts里 是一个对象 { "rId9": { ...具体的图片内容 } }
            part = paragraph.part.related_parts.get(embed)
            if part is None:
                continue
            png = png_or_skip(part.blob)
            if png is not None:
                images.append(png)
        return images

    def _table_block(self, table: Table) -> Block | None:
        merged = self._has_merge(table)# 判断当前这个表格是否有合并单元格
        # <table><tr><td> | --|-- |
        text = self._table_html(table) if merged else self._table_markdown(table)
        kind = "HTML（有合并单元格）" if merged else "Markdown"
        log_line(f"docx --- 表格 输出{kind} {text.replace(chr(10), ' / ')}")
        if not text:
            return None
        return Block("table", text)

    def _has_merge(self, table: Table) -> bool:
        for row in table._tbl.tr_lst:
            for cell in row.tc_lst:
                props = cell.tcPr
                if props is None:
                    continue
                if props.gridSpan is not None and int(props.gridSpan.val) > 1:
                    return True
                if props.vMerge is not None:
                    return True
        return False

    def _table_html(self, table: Table) -> str:
        rows = self._grid(table) # 将xml 的表格内容转换成为二维对象数组 [[ cell{ text， colspan, vmerge } ], [], []]
        lines = ["<table>"] # table结构 td th tbody
        for index, row in enumerate(rows):
            columns = []
            column = 0
            # row [ cell{ text， colspan, vmerge } ]
            for cell in row:
                # 第一个格子是套餐 一定是 restart
                if cell.vmerge == "continue":
                    column += cell.colspan
                    continue
                rowspan = self._rowspan(rows, index, column) if cell.vmerge == "restart" else 1
                # 套餐的 rowspan为 2 
                attrs = [] #这个attr 是一定会打到最后的 html 标签上去的
                if cell.colspan > 1:
                    attrs.append(f'colspan="{cell.colspan}"')
                if rowspan > 1:
                    attrs.append(f'rowspan="{rowspan}"')
                # 套餐这个格子 ["rowspan=2"]
                attr = (" " + " ".join(attrs)) if attrs else ""
                columns.append(f"<td{attr}>{html.escape(cell.text)}</td>")
                column += cell.colspan
            lines.append("<tr>" + "".join(columns) + "</tr>")
        lines.append("</table>")
        return "\n".join(lines)

    def _rowspan(self, rows: list[list["_Cell"]], row_index: int, column: int) -> int:
        span = 1
        #[[], [], []] # 0 
        for later in rows[row_index + 1 :]:
            cell = self._cell_at(later, column)
            if cell is not None and cell.vmerge == "continue":
                span += 1
                continue
            break
        return span

    def _cell_at(self, row: list["_Cell"], target: int) -> "_Cell | None":
        column = 0
        for cell in row:
            if column == target or column < target < column + cell.colspan:
                return cell
            column += cell.colspan
        return None

    def _grid(self, table: Table) -> list[list["_Cell"]]:
        rows: list[list[_Cell]] = []
                # ┌─────────┬──────────┬──────────┐
                # │ 套餐    │ 可用性承诺           │
                # │         ├──────────┼──────────┤
                # │         │ 月度     │ 赔付比例 │
                # ├─────────┼──────────┼──────────┤
                # │ 专业版  │ 99.9%    │ 10%      │
                # └─────────┴──────────┴──────────┘
                # table row
                # table column
                # table cell props
        for row in table._tbl.tr_lst: #tr_list表示这个表格的所有行数据[{ tc_list: [ { tcPr: {}, "w:t": "专业版 " }, {} , {}] }, {}, {}]
            cells: list[_Cell] = []
            for cell in row.tc_lst:
                props = cell.tcPr
                colspan = 1
                vmerge = None
                if props is not None and props.gridSpan is not None:
                    colspan = int(props.gridSpan.val) # 这一个格子横着占几列
                if props is not None and props.vMerge is not None:
                    vmerge = props.vMerge.val or "continue" # vmerge的 2 种取值: reastart, continue 
                text = "".join(node.text or "" for node in cell.xpath(".//w:t")).strip()
                cells.append(_Cell(text, colspan, vmerge))
            rows.append(cells)
        return rows # [[ cell{ text， colspan, vmerge } ], [], []]

    def _table_markdown(self, table: Table) -> str:
        rows = [[self._markdown_cell(cell) for cell in row.cells] for row in table.rows]
        if not rows or not rows[0]:
            return ""
        width = len(rows[0])

        def line(values: list[str]) -> str:
            padded = (values + [""] * width)[:width]
            return "| " + " | ".join(padded) + " |"

        lines = [line(rows[0]), "| " + " | ".join(["---"] * width) + " |"]
        lines.extend(line(row) for row in rows[1:])
        return "\n".join(lines)

    def _markdown_cell(self, cell) -> str:
        return cell.text.replace("|", "\\|").replace("\n", " ").strip()


@dataclass(frozen=True)
class _Cell:
    text: str
    colspan: int
    vmerge: str | None
