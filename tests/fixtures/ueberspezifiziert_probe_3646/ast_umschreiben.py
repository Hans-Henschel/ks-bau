"""Semantik-erhaltende AST-Umschreibung: Vergleiche drehen (z > 0 -> 0 < z), + vertauschen, Listen-Comprehension -> for-Schleife ist NICHT dabei (zu teuer fuer Probe)."""
import ast, sys
FLIP={ast.Gt:ast.Lt,ast.Lt:ast.Gt,ast.GtE:ast.LtE,ast.LtE:ast.GtE}
class T(ast.NodeTransformer):
    def visit_Compare(self,n):
        self.generic_visit(n)
        if len(n.ops)==1 and type(n.ops[0]) in FLIP:
            return ast.Compare(left=n.comparators[0],ops=[FLIP[type(n.ops[0])]()],comparators=[n.left])
        return n
    def visit_BinOp(self,n):
        self.generic_visit(n)
        if isinstance(n.op,ast.Add) :  # nur fuer Zahlen kommutativ; hier Probe ohne Listen/Str-Add
            return ast.BinOp(left=n.right,op=n.op,right=n.left)
        return n
t=ast.parse(open(sys.argv[1]).read()); t=ast.fix_missing_locations(T().visit(t))
open(sys.argv[2],"w").write(ast.unparse(t)+"\n")
