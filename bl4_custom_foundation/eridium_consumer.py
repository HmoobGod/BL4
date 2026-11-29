"""Eridium formula readback and separate source-only currency ledger helpers.
Formula coherence does NOT establish that a pickup consumes that formula.
"""
import math
import re
from .gameplay_fields import identity
from .weapon_rates import prop

ERIDIUM_ATTR='Att_PickupEridium_Multiplier'
ERIDIUM_EXPR='calc_eridium_pickup'
CASH_ATTR='Att_PickupCash_Multiplier'
CASH_EXPR='calc_cash_pickup'
UINT64=(1<<64)-1

def _finite_pos(v):
    if type(v) not in (int,float) or not math.isfinite(v) or not 0<v<=4e7:raise ValueError('invalid formula witness')
    return float(v)

def validate_eridium_formula_witness(eridium_mult,eridium_expr_val,cash_mult_before,cash_mult_after,cash_expr_before,cash_expr_after):
    em,ee,cb,ca,ceb,cea=map(_finite_pos,(eridium_mult,eridium_expr_val,cash_mult_before,cash_mult_after,cash_expr_before,cash_expr_after))
    if not math.isclose(em,ee,rel_tol=1e-6,abs_tol=1e-7):raise ValueError('Eridium expression disagrees with multiplier')
    if cb!=ca or ceb!=cea:raise ValueError('cash formula changed during Eridium witness')
    return em,ee,ca,cea

def _token(v):
    if type(v) is not str or not re.fullmatch(r'[A-Za-z0-9_./:-]{1,256}',v) or v.casefold() in ('none','null'):raise ValueError('invalid decoded currency token')
    return v

def extract_currency_balances(manager,decode_token):
    """Requires a verified FSToken decoder; not wired to native runtime."""
    if manager.Class._path_name()!='/Script/GbxGame.GbxCurrencyManager':raise ValueError('unexpected currency manager')
    inner=prop(manager.Class,'currencies','ZArrayProperty').Inner
    if type(inner).__name__!='ZStructProperty' or inner.Struct._path_name()!='/Script/GbxGame.GbxCurrency':raise ValueError('unexpected currency array')
    arr=manager.currencies;count=len(arr)
    if not 0<count<=128:raise ValueError('currency count')
    seen={}
    for item in arr:
        if len(seen)>=count or identity(item._type)!=identity(inner.Struct):raise ValueError('currency array changed')
        d=prop(item._type,'type','ZStructProperty')
        if not d.Struct._path_name().endswith('.SToken') or identity(item.type._type)!=identity(d.Struct):raise ValueError('expected typed FSToken wrapper')
        name=_token(decode_token(item.type));prop(item._type,'Amount','ZUInt64Property');amount=item.Amount
        if name.casefold() in seen or type(amount) is not int or not 0<=amount<=UINT64:raise ValueError('duplicate or invalid currency')
        seen[name.casefold()]=(name,amount)
    if len(arr)!=count or len(seen)!=count:raise ValueError('currency array changed')
    return dict(seen.values())

def diff_currency_balances(before,after,target_token_name):
    def checked(rows):
        out={}
        for name,amount in rows.items():
            n=_token(name)
            if n.casefold() in out or type(amount) is not int or not 0<=amount<=UINT64:raise ValueError('duplicate or invalid currency')
            out[n.casefold()]=(n,amount)
        return out
    a,b=checked(before),checked(after);target=_token(target_token_name).casefold()
    if a.keys()!=b.keys() or target not in a or any(a[k][0]!=b[k][0] for k in a):raise ValueError('currency identity set changed')
    return b[target][1]-a[target][1],{b[k][0]:b[k][1]-a[k][1] for k in b if k!=target and b[k][1]!=a[k][1]}
