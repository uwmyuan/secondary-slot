from pyomo.environ import *
model = AbstractModel()
# 创建集合
# 时刻
model.T0 = Set()
model.Tother = Set()
model.T = model.T0 | model.Tother #并集操作
# 待分配 进出口箱
model.N1 = Set()
model.N2 = Set()
# T0已堆存 进出口箱
model.M1 = Set()
model.M2 = Set()
# 港口堆场的贝、栈、层
model.I1 = Set()
model.J1coast = Set()
model.J1notcoast = Set()
model.J1 = model.J1coast | model.J1notcoast  #并集操作
model.K1 = Set()
#铁路堆场的贝、列、层
model.I2 = Set()
model.J2 = Set()
model.K2 = Set()
# 箱区
model.B1 = Set()
model.B2 = Set()
# 创建参数
#到达和离开时刻
model.Aimp=Param(model.N1)
model.Limp_n=Param(model.N1)
model.Aexp=Param(model.N2)
model.Lexp_n=Param(model.N2)
model.Limp_m=Param(model.M1)
model.Lexp_m=Param(model.M2)
# 0时刻 已堆存进出口箱 堆在什么位置
model.w1_liein_p=Param(model.T0, model.M1, model.I1, model.J1, model.K1, default=0)
model.w1_liein_r=Param(model.T0, model.M1, model.I2, model.J2, model.K2, default=0)
model.z1_liein_p=Param(model.T0, model.M2, model.I1, model.J1, model.K1, default=0)
model.z1_liein_r=Param(model.T0, model.M2, model.I2, model.J2, model.K2, default=0)
# 距离参数
model.Dship_to_p=Param(model.I1, model.J1)
model.Dship_to_r=Param(model.I2, model.J2)
model.Dtrain_to_p=Param(model.I1, model.J1)
model.Dtrain_to_r=Param(model.I2, model.J2, default=0)
model.Dp_to_ship=Param(model.I1, model.J1)
model.Dr_to_ship=Param(model.I2, model.J2)
model.Dp_to_train=Param(model.I1, model.J1)
model.Dr_to_train=Param(model.I2, model.J2, default=0)
model.Dp_to_r = Param(model.I1, model.J1, model.I2, model.J2)
model.Dr_to_p = Param(model.I2, model.J2, model.I1, model.J1)
# 创建变量
# 第一次 到达
model.y1_ar_p=Var(model.N1, model.I1, model.J1, model.K1, within=Binary)
model.y1_art_p=Var(model.T, model.N1, model.I1, model.J1, model.K1, within=Binary)
model.y1_ar_r=Var(model.N1, model.I2, model.J2, model.K2, within=Binary)
model.y1_art_r=Var(model.T, model.N1, model.I2, model.J2, model.K2, within=Binary)
model.t1n_imp_ar=Var(model.N1, within=NonNegativeIntegers)
model.x1_ar_p=Var(model.N2, model.I1, model.J1, model.K1, within=Binary)
model.x1_ar_r=Var(model.N2, model.I2, model.J2, model.K2, within=Binary)
model.t1n_exp_ar=Var(model.N2, within=NonNegativeIntegers)
model.x1_art_p=Var(model.T, model.N2, model.I1, model.J1, model.K1, within=Binary)
model.x1_art_r=Var(model.T, model.N2, model.I2, model.J2, model.K2, within=Binary)

# 第一次 离开
model.y1_let_p=Var(model.T, model.N1, model.I1, model.J1, model.K1, within=Binary)
model.y1_let_r=Var(model.T, model.N1, model.I2, model.J2, model.K2, within=Binary)
model.t1n_imp_le=Var(model.N1, within=NonNegativeIntegers)
model.x1_let_p=Var(model.T, model.N2, model.I1, model.J1, model.K1, within=Binary)
model.x1_let_r=Var(model.T, model.N2, model.I2, model.J2, model.K2, within=Binary)
model.t1n_exp_le=Var(model.N2, within=NonNegativeIntegers)
model.w1_let_p=Var(model.T, model.M1, model.I1, model.J1, model.K1, within=Binary)
model.w1_let_r=Var(model.T, model.M1, model.I2, model.J2, model.K2, within=Binary)
model.t1m_imp_le=Var(model.M1, within=NonNegativeIntegers)
model.z1_let_p=Var(model.T, model.M2, model.I1, model.J1, model.K1, within=Binary)
model.z1_let_r=Var(model.T, model.M2, model.I2, model.J2, model.K2, within=Binary)
model.t1m_exp_le=Var(model.M2, within=NonNegativeIntegers)
# 第二次 到达
model.y2_ar_r=Var(model.N1, model.I2, model.J2, model.K2, within=Binary)
model.y2_art_r=Var(model.T, model.N1, model.I2, model.J2, model.K2, within=Binary)
model.t2n_imp_ar=Var(model.N1, within=NonNegativeIntegers)
model.x2_ar_p=Var(model.N2, model.I1, model.J1, model.K1, within=Binary)
model.x2_art_p=Var(model.T, model.N2, model.I1, model.J1, model.K1, within=Binary)
model.t2n_exp_ar=Var(model.N2, within=NonNegativeIntegers)
model.w2_ar_r=Var(model.M1, model.I2, model.J2, model.K2, within=Binary)
model.w2_art_r=Var(model.T, model.M1, model.I2, model.J2, model.K2, within=Binary)
model.t2m_imp_ar=Var(model.M1, within=NonNegativeIntegers)
model.z2_ar_p=Var(model.M2, model.I1, model.J1, model.K1, within=Binary)
model.z2_art_p=Var(model.T, model.M2, model.I1, model.J1, model.K1, within=Binary)
model.t2m_exp_ar=Var(model.M2, within=NonNegativeIntegers)
# 第二次 离开
model.t2n_imp_le=Var(model.N1, within=NonNegativeIntegers)
model.y2_let_r=Var(model.T, model.N1, model.I2, model.J2, model.K2, within=Binary)
model.t2n_exp_le=Var(model.N2, within=NonNegativeIntegers)
model.x2_let_p=Var(model.T, model.N2, model.I1, model.J1, model.K1, within=Binary)
model.t2m_imp_le=Var(model.M1, within=NonNegativeIntegers)
model.w2_let_r=Var(model.T, model.M1, model.I2, model.J2, model.K2, within=Binary)
model.t2m_exp_le=Var(model.M2, within=NonNegativeIntegers)
model.z2_let_p=Var(model.T, model.M2, model.I1, model.J1, model.K1, within=Binary)
# 箱位空与非空的状态
model.O1=Var(model.T, model.I1, model.J1, model.K1, within=Binary)
model.O2=Var(model.T, model.I2, model.J2, model.K2, within=Binary)

# 箱区的工作量
model.F1 = Var(model.B1, within = NonNegativeIntegers)
model.F2 = Var(model.B2, within = NonNegativeIntegers)
# 与目标函数有关的变量
model.Fmax = Var(within = NonNegativeIntegers)
model.Fmin = Var(within = NonNegativeIntegers)
model.F = Var(within = NonNegativeIntegers)
model.D = Var(within = NonNegativeIntegers)
model.Dn1 = Var(model.N1,within = NonNegativeIntegers)
model.Dn2 = Var(model.N2,within = NonNegativeIntegers)
model.D1n1 = Var(model.N1,within = NonNegativeIntegers)
model.D2n1 = Var(model.N1,within = NonNegativeIntegers)
model.D3n1 = Var(model.N1,within = NonNegativeIntegers)
model.D1n2 = Var(model.N2,within = NonNegativeIntegers)
model.D2n2 = Var(model.N2,within = NonNegativeIntegers)
model.D3n2 = Var(model.N2,within = NonNegativeIntegers)
model.sita1 = Var(model.N1,model.I1,model.J1,model.K1,within = Binary)
model.sita2 = Var(model.N2,model.I2,model.J2,model.K2,within = Binary)
model.gamma1 = Var(model.N1,model.I1,model.J1,model.I2,model.J2,within=Binary)
model.gamma2 = Var(model.N2,model.I2,model.J2,model.I1,model.J1,within=Binary)

model.Dm1 = Var(model.M1,within = NonNegativeIntegers)
model.Dm2 = Var(model.M2,within = NonNegativeIntegers)
model.D2m1 = Var(model.M1,within = NonNegativeIntegers)
model.D3m1 = Var(model.M1,within = NonNegativeIntegers)
model.D2m2 = Var(model.M2,within = NonNegativeIntegers)
model.D3m2 = Var(model.M2,within = NonNegativeIntegers)
model.sita3 = Var(model.M1,model.I1,model.J1,model.K1,within = Binary)
model.sita4 = Var(model.M2,model.I2,model.J2,model.K2,within = Binary)
model.gamma3 = Var(model.M1,model.I1,model.J1,model.I2,model.J2,within=Binary)
model.gamma4 = Var(model.M2,model.I2,model.J2,model.I1,model.J1,within=Binary)

model.delta1=Var(model.B1,within=Binary) # if Fmax=F1[b1] then 1 else 0
model.delta2=Var(model.B2,within=Binary) # if Fmax=F2[b2] then 1 else 0
model.delta3=Var(model.B1,within=Binary) # if Fmin=F1[m1] then 1 else 0
model.delta4=Var(model.B2,within=Binary) # if Fmin=F2[m2] then 1 else 0
# 标量参数
M = 10000
C = 2
v = 6
g = 1
q = 1e-4
epsilon = 0

#目标函数
def NewObj(model):
    return model.D  #+ model.F
model.NewObj = Objective(rule=NewObj)

def NewObj(model):
    return model.D == sum(model.Dn1[n1] for n1 in model.N1) + sum(model.Dn2[n2] for n2 in model.N2) + \
                      sum(model.Dm1[m1] for m1 in model.M1) + sum(model.Dm2[m2] for m2 in model.M2)
model.NewObj = Constraint(rule=NewObj)

def Contry(model):
    return model.D <= 1314
model.Contry = Constraint(rule=Contry)

def Con158(model):
    return model.F == model.Fmax - model.Fmin
model.Con158 = Constraint(rule=Con158)
def Con159(model):
    return model.F <= epsilon 
model.Con159 = Constraint(rule=Con159)

#约束条件
#位置分配逻辑约束
def Con2(model, n1):
  return sum(model.y1_ar_p[n1,i1,j1,k1] for i1 in model.I1 for j1 in model.J1 for k1 in model.K1) + \
         sum(model.y1_ar_r[n1,i2,j2,k2] for i2 in model.I2 for j2 in model.J2 for k2 in model.K2) == 1
model.Con2 = Constraint(model.N1, rule=Con2)
def Con3(model, n2):
  return sum(model.x1_ar_p[n2,i1,j1,k1] for i1 in model.I1 for j1 in model.J1 for k1 in model.K1) + \
         sum(model.x1_ar_r[n2,i2,j2,k2] for i2 in model.I2 for j2 in model.J2 for k2 in model.K2) == 1
model.Con3 = Constraint(model.N2, rule=Con3)

#到达、离开时刻计算约束
def Con4(model, n1):
  return model.t1n_imp_ar[n1] == model.Aimp[n1] + \
         sum(model.y1_ar_p[n1,i1,j1,k1] * model.Dship_to_p[i1,j1] / v for i1 in model.I1 for j1 in model.J1 for k1 in model.K1) + \
         sum(model.y1_ar_r[n1, i2, j2,k2] * model.Dship_to_r[i2, j2] / v for i2 in model.I2 for j2 in model.J2 for k2 in model.K2) + 2*C
model.Con4 = Constraint(model.N1, rule=Con4)

def Con5(model, n1):
  return model.t1n_imp_ar[n1] <= model.Limp_n[n1] - q
model.Con5 = Constraint(model.N1, rule=Con5)

def Con6(model, n2):
  return model.t1n_exp_ar[n2] == model.Aexp[n2] + \
         sum(model.x1_ar_p[n2,i1,j1,k1] * model.Dtrain_to_p[i1,j1] / v for i1 in model.I1 for j1 in model.J1 for k1 in model.K1) + \
         sum(model.x1_ar_r[n2, i2, j2,k2] * model.Dtrain_to_r[i2, j2] / v for i2 in model.I2 for j2 in model.J2 for k2 in model.K2) + 2*C
model.Con6 = Constraint(model.N2, rule=Con6)

def Con7(model, n2):
  return model.t1n_exp_ar[n2] <= model.Lexp_n[n2] - q
model.Con7 = Constraint(model.N2, rule=Con7)

def Con8(model,n1,i1,j1,k1):
    return sum(model.y1_let_p[t,n1,i1,j1,k1] for t in model.T) == model.y1_ar_p[n1,i1,j1,k1]
model.Con8 = Constraint(model.N1, model.I1, model.J1, model.K1, rule=Con8)
def Con9(model,n1,i2,j2,k2):
    return sum(model.y1_let_r[t,n1,i2,j2,k2] for t in model.T) == model.y1_ar_r[n1,i2,j2,k2]
model.Con9 = Constraint(model.N1, model.I2, model.J2, model.K2, rule=Con9)
def Con10(model,n2,i1,j1,k1):
    return sum(model.x1_let_p[t,n2,i1,j1,k1] for t in model.T) == model.x1_ar_p[n2,i1,j1,k1]
model.Con10 = Constraint(model.N2, model.I1, model.J1, model.K1, rule=Con10)
def Con11(model,n2,i2,j2,k2):
    return sum(model.x1_let_r[t,n2,i2,j2,k2] for t in model.T) == model.x1_ar_r[n2,i2,j2,k2]
model.Con11 = Constraint(model.N2, model.I2, model.J2, model.K2, rule=Con11)

def Con12(model, n1):
    return model.t1n_imp_le[n1] == sum(t * model.y1_let_p[t,n1,i1,j1,k1] for t in model.T for i1 in model.I1 for j1 in model.J1 for k1 in model.K1) + \
            sum(t * model.y1_let_r[t,n1,i2,j2,k2] for t in model.T for i2 in model.I2 for j2 in model.J2 for k2 in model.K2)
model.Con12 = Constraint(model.N1, rule=Con12)
def Con13(model, n2):
    return model.t1n_exp_le[n2] == sum(t * model.x1_let_p[t,n2,i1,j1,k1] for t in model.T for i1 in model.I1 for j1 in model.J1 for k1 in model.K1) + \
            sum(t * model.x1_let_r[t,n2,i2,j2,k2] for t in model.T for i2 in model.I2 for j2 in model.J2 for k2 in model.K2)
model.Con13 = Constraint(model.N2, rule=Con13)

def Con14(model, n1):
  return sum(model.y2_ar_r[n1,i2,j2,k2] for i2 in model.I2 for j2 in model.J2 for k2 in model.K2) <= \
            sum(model.y1_ar_p[n1,i1,j1,k1] for i1 in model.I1 for j1 in model.J1 for k1 in model.K1)
model.Con14 = Constraint(model.N1, rule=Con14)

def Con15(model,n1):
  return model.t1n_imp_le[n1] <= (model.Limp_n[n1] - C - 1) * (1 - sum(model.y2_ar_r[n1,i2,j2,k2] for i2 in model.I2 for j2 in model.J2 for k2 in model.K2)) - \
         sum(model.y1_ar_r[n1,i2,j2,k2] * model.Dr_to_train[i2,j2] / v for i2 in model.I2 for j2 in model.J2 for k2 in model.K2) - \
         sum(model.sita1[n1,i1,j1,k1] * model.Dp_to_train[i1,j1] / v for i1 in model.I1 for j1 in model.J1 for k1 in model.K1) + \
         M * sum(model.y2_ar_r[n1,i2,j2,k2] for i2 in model.I2 for j2 in model.J2 for k2 in model.K2)
model.Con15 = Constraint(model.N1, rule=Con15)
def Con16(model,n1):
  return model.t1n_imp_le[n1] >= (model.Limp_n[n1] - C - 1) * (1 - sum(model.y2_ar_r[n1,i2,j2,k2] for i2 in model.I2 for j2 in model.J2 for k2 in model.K2)) - \
         sum(model.y1_ar_r[n1,i2,j2,k2] * model.Dr_to_train[i2,j2] / v for i2 in model.I2 for j2 in model.J2 for k2 in model.K2) - \
         sum(model.sita1[n1,i1,j1,k1] * model.Dp_to_train[i1,j1] / v for i1 in model.I1 for j1 in model.J1 for k1 in model.K1) - \
         M * sum(model.y2_ar_r[n1,i2,j2,k2] for i2 in model.I2 for j2 in model.J2 for k2 in model.K2)
model.Con16 = Constraint(model.N1, rule=Con16)
def Con17(model,n1,i1,j1,k1):
   return model.sita1[n1,i1,j1,k1] >= model.y1_ar_p[n1,i1,j1,k1] - sum(model.y2_ar_r[n1,i2,j2,k2] for i2 in model.I2 for j2 in model.J2 for k2 in model.K2)
model.Con17 = Constraint(model.N1, model.I1, model.J1, model.K1, rule=Con17)
def Con18(model,n1,i1,j1,k1):
   return model.sita1[n1,i1,j1,k1] <= 1 - sum(model.y2_ar_r[n1,i2,j2,k2] for i2 in model.I2 for j2 in model.J2 for k2 in model.K2)
model.Con18 = Constraint(model.N1, model.I1, model.J1, model.K1, rule=Con18)
def Con19(model,n1,i1,j1,k1):
   return model.sita1[n1,i1,j1,k1] <= model.y1_ar_p[n1,i1,j1,k1]
model.Con19 = Constraint(model.N1, model.I1, model.J1, model.K1, rule=Con19) 

def Con20(model, n1):
  return model.t1n_imp_le[n1] >= model.t1n_imp_ar[n1] + C + q
model.Con20 = Constraint(model.N1, rule=Con20)
def Con21(model, n1):
  return model.t1n_imp_le[n1] <= model.Limp_n[n1] - q
model.Con21 = Constraint(model.N1, rule=Con21)

def Con22(model, n2):
  return sum(model.x2_ar_p[n2,i1,j1,k1] for i1 in model.I1 for j1 in model.J1 for k1 in model.K1) <= \
            sum(model.x1_ar_r[n2,i2,j2,k2] for i2 in model.I2 for j2 in model.J2 for k2 in model.K2)
model.Con22 = Constraint(model.N2, rule=Con22)

def Con23(model,n2):
  return model.t1n_exp_le[n2] <= (model.Lexp_n[n2] - C - 1) * (1 - sum(model.x2_ar_p[n2,i1,j1,k1] for i1 in model.I1 for j1 in model.J1 for k1 in model.K1)) - \
         sum(model.x1_ar_p[n2,i1,j1,k1] * model.Dp_to_ship[i1,j1] / v for i1 in model.I1 for j1 in model.J1 for k1 in model.K1) - \
         sum(model.sita2[n2,i2,j2,k2] * model.Dr_to_ship[i2,j2] / v for i2 in model.I2 for j2 in model.J2 for k2 in model.K2) + \
         M * sum(model.x2_ar_p[n2,i1,j1,k1] for i1 in model.I1 for j1 in model.J1 for k1 in model.K1)
model.Con23 = Constraint(model.N2, rule=Con23)
def Con24(model,n2):
  return model.t1n_exp_le[n2] >= (model.Lexp_n[n2] - C - 1) * (1 - sum(model.x2_ar_p[n2,i1,j1,k1] for i1 in model.I1 for j1 in model.J1 for k1 in model.K1)) - \
         sum(model.x1_ar_p[n2,i1,j1,k1] * model.Dp_to_ship[i1,j1] / v for i1 in model.I1 for j1 in model.J1 for k1 in model.K1) - \
         sum(model.sita2[n2,i2,j2,k2] * model.Dr_to_ship[i2,j2] / v for i2 in model.I2 for j2 in model.J2 for k2 in model.K2) - \
         M * sum(model.x2_ar_p[n2,i1,j1,k1] for i1 in model.I1 for j1 in model.J1 for k1 in model.K1)
model.Con24 = Constraint(model.N2, rule=Con24)

def Con25(model,n2,i2,j2,k2):
   return model.sita2[n2,i2,j2,k2] >= model.x1_ar_r[n2,i2,j2,k2] - sum(model.x2_ar_p[n2,i1,j1,k1] for i1 in model.I1 for j1 in model.J1 for k1 in model.K1)
model.Con25 = Constraint(model.N2, model.I2, model.J2, model.K2, rule=Con25)
def Con26(model,n2,i2,j2,k2):
   return model.sita2[n2,i2,j2,k2] <= 1 - sum(model.x2_ar_p[n2,i1,j1,k1] for i1 in model.I1 for j1 in model.J1 for k1 in model.K1)
model.Con26 = Constraint(model.N2, model.I2, model.J2, model.K2, rule=Con26)
def Con27(model,n2,i2,j2,k2):
   return model.sita2[n2,i2,j2,k2] <= model.x1_ar_r[n2,i2,j2,k2]
model.Con27 = Constraint(model.N2, model.I2, model.J2, model.K2, rule=Con27)

def Con28(model, n2):
  return model.t1n_exp_le[n2] >= model.t1n_exp_ar[n2] + C + q
model.Con28 = Constraint(model.N2, rule=Con28)
def Con29(model, n2):
  return model.t1n_exp_le[n2] <= model.Lexp_n[n2] - q
model.Con29 = Constraint(model.N2, rule=Con29)

def Con30(model, n1):
  return model.t2n_imp_ar[n1] == model.t1n_imp_le[n1] + C + sum(model.y1_ar_r[n1,i2,j2,k2] * model.Dr_to_train[i2,j2] / v for i2 in model.I2 for j2 in model.J2 for k2 in model.K2) + \
         sum(model.sita1[n1,i1,j1,k1] * model.Dp_to_train[i1,j1] / v for i1 in model.I1 for j1 in model.J1 for k1 in model.K1) + \
         sum(model.gamma1[n1,i1,j1,i2,j2] * model.Dp_to_r[i1,j1,i2,j2] / v for i1 in model.I1 for j1 in model.J1 for i2 in model.I2 for j2 in model.J2) 
model.Con30 = Constraint(model.N1, rule=Con30)

def Con31(model,n1,i1,j1,i2,j2):
  return model.gamma1[n1,i1,j1,i2,j2] <= sum(model.y1_ar_p[n1,i1,j1,k1] for k1 in model.K1) 
model.Con31 = Constraint(model.N1, model.I1, model.J1, model.I2, model.J2, rule=Con31)
def Con32(model,n1,i1,j1,i2,j2):
  return model.gamma1[n1,i1,j1,i2,j2] <= sum(model.y2_ar_r[n1,i2,j2,k2] for k2 in model.K2)
model.Con32 = Constraint(model.N1, model.I1, model.J1, model.I2, model.J2, rule=Con32)
def Con33(model,n1,i1,j1,i2,j2):
  return model.gamma1[n1,i1,j1,i2,j2] >= sum(model.y1_ar_p[n1,i1,j1,k1] for k1 in model.K1) + sum(model.y2_ar_r[n1,i2,j2,k2] for k2 in model.K2) - 1
model.Con33 = Constraint(model.N1, model.I1, model.J1, model.I2, model.J2, rule=Con33)

def Con34(model, n1):
  return model.t2n_imp_ar[n1] <= model.Limp_n[n1] - q
model.Con34 = Constraint(model.N1, rule=Con34)

def Con35(model, n2):
  return model.t2n_exp_ar[n2] == model.t1n_exp_le[n2] + C + sum(model.x1_ar_p[n2,i1,j1,k1] * model.Dp_to_ship[i1,j1] / v for i1 in model.I1 for j1 in model.J1 for k1 in model.K1) + \
         sum(model.sita2[n2,i2,j2,k2] * model.Dr_to_ship[i2,j2] / v for i2 in model.I2 for j2 in model.J2 for k2 in model.K2) + \
         sum(model.gamma2[n2,i2,j2,i1,j1] * model.Dr_to_p[i2,j2,i1,j1] / v for i2 in model.I2 for j2 in model.J2 for i1 in model.I1 for j1 in model.J1) 
model.Con35 = Constraint(model.N2, rule=Con35)

def Con36(model,n2,i2,j2,i1,j1):
  return model.gamma2[n2,i2,j2,i1,j1] <= sum(model.x1_ar_r[n2,i2,j2,k2] for k2 in model.K2) 
model.Con36 = Constraint(model.N2, model.I2, model.J2, model.I1, model.J1, rule=Con36)
def Con37(model,n2,i2,j2,i1,j1):
  return model.gamma2[n2,i2,j2,i1,j1] <= sum(model.x2_ar_p[n2,i1,j1,k1] for k1 in model.K1)
model.Con37 = Constraint(model.N2, model.I2, model.J2, model.I1, model.J1, rule=Con37)
def Con38(model,n2,i2,j2,i1,j1):
  return model.gamma2[n2,i2,j2,i1,j1] >= sum(model.x1_ar_r[n2,i2,j2,k2] for k2 in model.K2) + sum(model.x2_ar_p[n2,i1,j1,k1] for k1 in model.K1) - 1
model.Con38 = Constraint(model.N2, model.I2, model.J2, model.I1, model.J1, rule=Con38)

def Con39(model, n2):
  return model.t2n_exp_ar[n2] <= model.Lexp_n[n2] - q
model.Con39 = Constraint(model.N2, rule=Con39)

def Con40(model, n1):
  return model.t2n_imp_le[n1] == model.Limp_n[n1] - (C + 1) * sum(model.y2_ar_r[n1,i2,j2,k2] for i2 in model.I2 for j2 in model.J2 for k2 in model.K2) - \
         sum(model.y2_ar_r[n1,i2,j2,k2] * model.Dr_to_train[i2,j2] / v for i2 in model.I2 for j2 in model.J2 for k2 in model.K2)
model.Con40 = Constraint(model.N1, rule=Con40)
def Con41(model, n1):
  return model.t2n_imp_le[n1] >= model.t2n_imp_ar[n1] + C + q - M * (1-sum(model.y2_ar_r[n1,i2,j2,k2] for i2 in model.I2 for j2 in model.J2 for k2 in model.K2))
model.Con41 = Constraint(model.N1, rule=Con41)

def Con42(model, n2):
  return model.t2n_exp_le[n2] == model.Lexp_n[n2] - (C + 1) * sum(model.x2_ar_p[n2,i1,j1,k1] for i1 in model.I1 for j1 in model.J1 for k1 in model.K1) - \
         sum(model.x2_ar_p[n2,i1,j1,k1] * model.Dp_to_ship[i1,j1] / v for i1 in model.I1 for j1 in model.J1 for k1 in model.K1) 
model.Con42 = Constraint(model.N2, rule=Con42)
def Con43(model, n2):
  return model.t2n_exp_le[n2] >= model.t2n_exp_ar[n2] + C + q - M * (1-sum(model.x2_ar_p[n2,i1,j1,k1] for i1 in model.I1 for j1 in model.J1 for k1 in model.K1))
model.Con43 = Constraint(model.N2, rule=Con43)

#已堆存箱
def Con44(model,m1,i1,j1,k1):
    return model.w1_liein_p[0,m1,i1,j1,k1] == sum(model.w1_let_p[t,m1,i1,j1,k1] for t in model.T)
model.Con44 = Constraint(model.M1, model.I1, model.J1, model.K1, rule=Con44)

def Con46(model,m1,i2,j2,k2):
    return model.w1_liein_r[0,m1,i2,j2,k2] == sum(model.w1_let_r[t,m1,i2,j2,k2] for t in model.T)
model.Con46 = Constraint(model.M1, model.I2, model.J2, model.K2, rule=Con46)

def Con48(model,m2,i1,j1,k1):
    return sum(model.z1_let_p[t,m2,i1,j1,k1] for t in model.T) == model.z1_liein_p[0,m2,i1,j1,k1]
model.Con48 = Constraint(model.M2, model.I1, model.J1, model.K1, rule=Con48)

def Con50(model,m2,i2,j2,k2):
    return sum(model.z1_let_r[t,m2,i2,j2,k2] for t in model.T) == model.z1_liein_r[0,m2,i2,j2,k2]
model.Con50 = Constraint(model.M2, model.I2, model.J2, model.K2, rule=Con50)

def Con52(model, m1):
  return model.t1m_imp_le[m1] == sum(t * model.w1_let_p[t,m1,i1,j1,k1] for t in model.T for i1 in model.I1 for j1 in model.J1 for k1 in model.K1) + \
         sum(t * model.w1_let_r[t, m1, i2, j2, k2] for t in model.T for i2 in model.I2 for j2 in model.J2 for k2 in model.K2)
model.Con52 = Constraint(model.M1, rule=Con52)

def Con53(model, m2):
  return model.t1m_exp_le[m2] == sum(t * model.z1_let_p[t,m2,i1,j1,k1] for t in model.T for i1 in model.I1 for j1 in model.J1 for k1 in model.K1) + \
         sum(t * model.z1_let_r[t,m2,i2,j2,k2] for t in model.T for i2 in model.I2 for j2 in model.J2 for k2 in model.K2)
model.Con53 = Constraint(model.M2, rule=Con53)

def Con54(model,m1):
  return sum(model.w2_ar_r[m1,i2,j2,k2] for i2 in model.I2 for j2 in model.J2 for k2 in model.K2) <= \
         sum(model.w1_liein_p[0,m1,i1,j1,k1] for i1 in model.I1 for j1 in model.J1 for k1 in model.K1)
model.Con54 = Constraint(model.M1, rule=Con54)

def Con55(model,m1):
  return model.t1m_imp_le[m1] <= (model.Limp_m[m1] - C - 1) * (1 - sum(model.w2_ar_r[m1,i2,j2,k2] for i2 in model.I2 for j2 in model.J2 for k2 in model.K2)) - \
         sum(model.w1_liein_r[0,m1,i2,j2,k2] * model.Dr_to_train[i2,j2] / v for i2 in model.I2 for j2 in model.J2 for k2 in model.K2) - \
         sum(model.sita3[m1,i1,j1,k1] * model.Dp_to_train[i1,j1] / v for i1 in model.I1 for j1 in model.J1 for k1 in model.K1) + \
         M * sum(model.w2_ar_r[m1,i2,j2,k2] for i2 in model.I2 for j2 in model.J2 for k2 in model.K2)
model.Con55 = Constraint(model.M1, rule=Con55)
def Con56(model,m1):
  return model.t1m_imp_le[m1] >= (model.Limp_m[m1] - C - 1) * (1 - sum(model.w2_ar_r[m1,i2,j2,k2] for i2 in model.I2 for j2 in model.J2 for k2 in model.K2)) - \
         sum(model.w1_liein_r[0,m1,i2,j2,k2] * model.Dr_to_train[i2,j2] / v for i2 in model.I2 for j2 in model.J2 for k2 in model.K2) - \
         sum(model.sita3[m1,i1,j1,k1] * model.Dp_to_train[i1,j1] / v for i1 in model.I1 for j1 in model.J1 for k1 in model.K1) - \
         M * sum(model.w2_ar_r[m1,i2,j2,k2] for i2 in model.I2 for j2 in model.J2 for k2 in model.K2)
model.Con56 = Constraint(model.M1, rule=Con56)
def Con57(model,m1,i1,j1,k1):
   return model.sita3[m1,i1,j1,k1] >= model.w1_liein_p[0,m1,i1,j1,k1] - sum(model.w2_ar_r[m1,i2,j2,k2] for i2 in model.I2 for j2 in model.J2 for k2 in model.K2)
model.Con57 = Constraint(model.M1, model.I1, model.J1, model.K1, rule=Con57)
def Con58(model,m1,i1,j1,k1):
   return model.sita3[m1,i1,j1,k1] <= 1 - sum(model.w2_ar_r[m1,i2,j2,k2] for i2 in model.I2 for j2 in model.J2 for k2 in model.K2)
model.Con58 = Constraint(model.M1, model.I1, model.J1, model.K1, rule=Con58)
def Con59(model,m1,i1,j1,k1):
   return model.sita3[m1,i1,j1,k1] <= model.w1_liein_p[0,m1,i1,j1,k1]
model.Con59 = Constraint(model.M1, model.I1, model.J1, model.K1, rule=Con59)
def Con60(model, m1):
  return model.t1m_imp_le[m1] >= 0 + C + q
model.Con60 = Constraint(model.M1, rule=Con60)
def Con61(model, m1):
  return model.t1m_imp_le[m1] <= model.Limp_m[m1] - q
model.Con61 = Constraint(model.M1, rule=Con61)

def Con62(model,m2):
  return sum(model.z2_ar_p[m2,i1,j1,k1] for i1 in model.I1 for j1 in model.J1 for k1 in model.K1) <= \
         sum(model.z1_liein_r[t,m2,i2,j2,k2] for t in model.T0 for i2 in model.I2 for j2 in model.J2 for k2 in model.K2)
model.Con62 = Constraint(model.M2, rule=Con62)

def Con63(model, m2):
  return model.t1m_exp_le[m2] <= (model.Lexp_m[m2] - C - 1) * (1- sum(model.z2_ar_p[m2,i1,j1,k1] for i1 in model.I1 for j1 in model.J1 for k1 in model.K1)) - \
         sum(model.z1_liein_p[0,m2,i1,j1,k1] * model.Dp_to_ship[i1,j1] / v for i1 in model.I1 for j1 in model.J1 for k1 in model.K1) - \
         sum(model.sita4[m2,i2,j2,k2] * model.Dr_to_ship[i2,j2] / v for i2 in model.I2 for j2 in model.J2 for k2 in model.K2) + \
         M * sum(model.z2_ar_p[m2,i1,j1,k1] for i1 in model.I1 for j1 in model.J1 for k1 in model.K1)
model.Con63 = Constraint(model.M2, rule=Con63)
def Con64(model, m2):
  return model.t1m_exp_le[m2] >= (model.Lexp_m[m2] - C - 1) * (1- sum(model.z2_ar_p[m2,i1,j1,k1] for i1 in model.I1 for j1 in model.J1 for k1 in model.K1)) - \
         sum(model.z1_liein_p[0,m2,i1,j1,k1] * model.Dp_to_ship[i1,j1] / v for i1 in model.I1 for j1 in model.J1 for k1 in model.K1) - \
         sum(model.sita4[m2,i2,j2,k2] * model.Dr_to_ship[i2,j2] / v for i2 in model.I2 for j2 in model.J2 for k2 in model.K2) - \
         M * sum(model.z2_ar_p[m2,i1,j1,k1] for i1 in model.I1 for j1 in model.J1 for k1 in model.K1)
model.Con64 = Constraint(model.M2, rule=Con64)

def Con65(model,m2,i2,j2,k2):
   return model.sita4[m2,i2,j2,k2] >= model.z1_liein_r[0,m2,i2,j2,k2] - sum(model.z2_ar_p[m2,i1,j1,k1] for i1 in model.I1 for j1 in model.J1 for k1 in model.K1)
model.Con65 = Constraint(model.M2, model.I2, model.J2, model.K2, rule=Con65)
def Con66(model,m2,i2,j2,k2):
   return model.sita4[m2,i2,j2,k2] <= 1 - sum(model.z2_ar_p[m2,i1,j1,k1] for i1 in model.I1 for j1 in model.J1 for k1 in model.K1)
model.Con66 = Constraint(model.M2, model.I2, model.J2, model.K2, rule=Con66)
def Con67(model,m2,i2,j2,k2):
   return model.sita4[m2,i2,j2,k2] <= model.z1_liein_r[0,m2,i2,j2,k2]
model.Con67 = Constraint(model.M2, model.I2, model.J2, model.K2, rule=Con67)

def Con68(model, m2):
  return model.t1m_exp_le[m2] >= 0 + C + q
model.Con68 = Constraint(model.M2, rule=Con68)
def Con69(model, m2):
  return model.t1m_exp_le[m2] <= model.Lexp_m[m2] - q
model.Con69 = Constraint(model.M2, rule=Con69)

def Con70(model, m1):
  return model.t2m_imp_ar[m1] == model.t1m_imp_le[m1] + C + \
         sum(model.w1_liein_r[0,m1,i2,j2,k2] * model.Dr_to_train[i2,j2] / v for i2 in model.I2 for j2 in model.J2 for k2 in model.K2) + \
         sum(model.sita3[m1,i1,j1,k1] * model.Dp_to_train[i1,j1] / v for i1 in model.I1 for j1 in model.J1 for k1 in model.K1) + \
         sum(model.gamma3[m1,i1,j1,i2,j2] * model.Dp_to_r[i1,j1,i2,j2] / v  for i1 in model.I1 for j1 in model.J1 for i2 in model.I2 for j2 in model.J2)
model.Con70 = Constraint(model.M1, rule=Con70)

def Con71(model,m1,i1,j1,i2,j2):
  return model.gamma3[m1,i1,j1,i2,j2] <= sum(model.w1_liein_p[0,m1,i1,j1,k1] for k1 in model.K1) 
model.Con71 = Constraint(model.M1, model.I1, model.J1, model.I2, model.J2, rule=Con71)
def Con72(model,m1,i1,j1,i2,j2):
  return model.gamma3[m1,i1,j1,i2,j2] <= sum(model.w2_ar_r[m1,i2,j2,k2] for k2 in model.K2)
model.Con72 = Constraint(model.M1, model.I1, model.J1, model.I2, model.J2, rule=Con72)
def Con73(model,m1,i1,j1,i2,j2):
  return model.gamma3[m1,i1,j1,i2,j2] >= sum(model.w1_liein_p[0,m1,i1,j1,k1] for k1 in model.K1) + sum(model.w2_ar_r[m1,i2,j2,k2] for k2 in model.K2) - 1
model.Con73 = Constraint(model.M1, model.I1, model.J1, model.I2, model.J2, rule=Con73)
def Con74(model, m1):
  return model.t2m_imp_ar[m1] <= model.Limp_m[m1] - q
model.Con74 = Constraint(model.M1, rule=Con74)

def Con75(model, m2):
  return model.t2m_exp_ar[m2] == model.t1m_exp_le[m2] + C + \
         sum(model.z1_liein_p[0,m2,i1,j1,k1] * model.Dp_to_ship[i1,j1] / v for i1 in model.I1 for j1 in model.J1 for k1 in model.K1) + \
         sum(model.sita4[m2,i2,j2,k2] * model.Dr_to_ship[i2,j2] / v for i2 in model.I2 for j2 in model.J2 for k2 in model.K2) + \
         sum(model.gamma4[m2,i2,j2,i1,j1] * model.Dr_to_p[i2,j2,i1,j1] / v for i1 in model.I1 for j1 in model.J1 for i2 in model.I2 for j2 in model.J2)
model.Con75 = Constraint(model.M2, rule=Con75)

def Con76(model,m2,i1,j1,i2,j2):
  return model.gamma4[m2,i2,j2,i1,j1] <= sum(model.z1_liein_r[0,m2,i2,j2,k2] for k2 in model.K2) 
model.Con76 = Constraint(model.M2, model.I1, model.J1, model.I2, model.J2, rule=Con76)
def Con77(model,m2,i1,j1,i2,j2):
  return model.gamma4[m2,i2,j2,i1,j1] <= sum(model.z2_ar_p[m2,i1,j1,k1] for k1 in model.K1)
model.Con77 = Constraint(model.M2, model.I1, model.J1, model.I2, model.J2, rule=Con77)
def Con78(model,m2,i1,j1,i2,j2):
  return model.gamma4[m2,i2,j2,i1,j1] >= sum(model.z1_liein_r[0,m2,i2,j2,k2] for k2 in model.K2) + sum(model.z2_ar_p[m2,i1,j1,k1] for k1 in model.K1) - 1
model.Con78 = Constraint(model.M2, model.I1, model.J1, model.I2, model.J2, rule=Con78)

def Con79(model, m2):
  return model.t2m_exp_ar[m2] <= model.Lexp_m[m2] - q
model.Con79 = Constraint(model.M2, rule=Con79)

def Con80(model, m1):
  return model.t2m_imp_le[m1] == model.Limp_m[m1] - (C + 1) * sum(model.w2_ar_r[m1,i2,j2,k2] for i2 in model.I2 for j2 in model.J2 for k2 in model.K2) - \
         sum(model.w2_ar_r[m1,i2,j2,k2] * model.Dr_to_train[i2,j2] / v for i2 in model.I2 for j2 in model.J2 for k2 in model.K2)
model.Con80 = Constraint(model.M1, rule=Con80)

def Con81(model, m1):
  return model.t2m_imp_le[m1] >= model.t2m_imp_ar[m1] + C + q - M * (1-sum(model.w2_ar_r[m1,i2,j2,k2] for i2 in model.I2 for j2 in model.J2 for k2 in model.K2))
model.Con81 = Constraint(model.M1, rule=Con81)

def Con82(model, m2):
  return model.t2m_exp_le[m2] == model.Lexp_m[m2] - (C + 1) * sum(model.z2_ar_p[m2,i1,j1,k1] for i1 in model.I1 for j1 in model.J1 for k1 in model.K1) - \
         sum(model.z2_ar_p[m2,i1,j1,k1] * model.Dp_to_ship[i1,j1] / v for i1 in model.I1 for j1 in model.J1 for k1 in model.K1)
model.Con82 = Constraint(model.M2, rule=Con82)

def Con83(model, m2):
  return model.t2m_exp_le[m2] >= model.t2m_exp_ar[m2] + C + q - M * (1-sum(model.z2_ar_p[m2,i1,j1,k1] for i1 in model.I1 for j1 in model.J1 for k1 in model.K1))
model.Con83= Constraint(model.M2, rule=Con83)

def Con84(model,i1,j1,k1):
    return model.O1[0,i1,j1,k1] == sum(model.w1_liein_p[0,m1,i1,j1,k1] for m1 in model.M1) + sum(model.z1_liein_p[0,m2,i1,j1,k1] for m2 in model.M2)
model.Con84 = Constraint(model.I1, model.J1,model.K1, rule=Con84)
def Con85(model,i2,j2,k2):
    return model.O2[0,i2,j2,k2] == sum(model.w1_liein_r[0,m1,i2,j2,k2] for m1 in model.M1) + sum(model.z1_liein_r[0,m2,i2,j2,k2] for m2 in model.M2)
model.Con85 = Constraint(model.I2, model.J2,model.K2, rule=Con85)

def Con86(model, n1,i1,j1,k1):
  return model.y1_ar_p[n1,i1,j1,k1] == sum(model.y1_art_p[t,n1,i1,j1,k1] for t in model.T)
model.Con86 = Constraint(model.N1, model.I1, model.J1, model.K1, rule=Con86)
def Con87(model, n1,i2,j2,k2):
  return model.y1_ar_r[n1,i2,j2,k2] == sum(model.y1_art_r[t,n1,i2,j2,k2] for t in model.T)
model.Con87 = Constraint(model.N1, model.I2, model.J2, model.K2, rule=Con87)
def Con88(model, n1):
    return model.t1n_imp_ar[n1] == sum(t * model.y1_art_p[t,n1,i1,j1,k1] for t in model.T for i1 in model.I1 for j1 in model.J1 for k1 in model.K1) + \
            sum(t * model.y1_art_r[t,n1,i2,j2,k2] for t in model.T for i2 in model.I2 for j2 in model.J2 for k2 in model.K2)
model.Con88 = Constraint(model.N1, rule=Con88)

def Con89(model, n2,i1,j1,k1):
  return model.x1_ar_p[n2,i1,j1,k1] == sum(model.x1_art_p[t,n2,i1,j1,k1] for t in model.T)
model.Con89 = Constraint(model.N2, model.I1, model.J1, model.K1, rule=Con89)
def Con90(model, n2,i2,j2,k2):
  return model.x1_ar_r[n2,i2,j2,k2] == sum(model.x1_art_r[t,n2,i2,j2,k2] for t in model.T)
model.Con90 = Constraint(model.N2, model.I2, model.J2, model.K2, rule=Con90)
def Con91(model, n2):
    return model.t1n_exp_ar[n2] == sum(t * model.x1_art_p[t,n2,i1,j1,k1] for t in model.T for i1 in model.I1 for j1 in model.J1 for k1 in model.K1) + \
            sum(t * model.x1_art_r[t,n2,i2,j2,k2] for t in model.T for i2 in model.I2 for j2 in model.J2 for k2 in model.K2)
model.Con91 = Constraint(model.N2, rule=Con91)

def Con92(model, n1,i2,j2,k2):
  return model.y2_ar_r[n1,i2,j2,k2] == sum(model.y2_art_r[t,n1,i2,j2,k2] for t in model.T)
model.Con92 = Constraint(model.N1, model.I2, model.J2, model.K2, rule=Con92)
def Con93(model, n2,i1,j1,k1):
  return model.x2_ar_p[n2,i1,j1,k1] == sum(model.x2_art_p[t,n2,i1,j1,k1] for t in model.T)
model.Con93 = Constraint(model.N2, model.I1, model.J1, model.K1, rule=Con93)
def Con94(model, n1):
  return model.t2n_imp_ar[n1] <= sum(t * model.y2_art_r[t, n1, i2, j2, k2] for t in model.T for i2 in model.I2 for j2 in model.J2 for k2 in model.K2) + \
             M * (1-sum(model.y2_ar_r[n1, i2, j2, k2] for i2 in model.I2 for j2 in model.J2 for k2 in model.K2))
model.Con94 = Constraint(model.N1, rule=Con94)
def Con95(model, n1):
  return model.t2n_imp_ar[n1] >= sum(t * model.y2_art_r[t, n1, i2, j2, k2] for t in model.T for i2 in model.I2 for j2 in model.J2 for k2 in model.K2) - \
             M * (1-sum(model.y2_ar_r[n1, i2, j2, k2] for i2 in model.I2 for j2 in model.J2 for k2 in model.K2))
model.Con95 = Constraint(model.N1, rule=Con95)
def Con96(model, n2):
  return model.t2n_exp_ar[n2] <= sum(t * model.x2_art_p[t, n2, i1, j1, k1] for t in model.T for i1 in model.I1 for j1 in model.J1 for k1 in model.K1) + \
             M * (1-sum(model.x2_ar_p[n2, i1, j1, k1] for i1 in model.I1 for j1 in model.J1 for k1 in model.K1))
model.Con96 = Constraint(model.N2, rule=Con96)
def Con97(model, n2):
  return model.t2n_exp_ar[n2] >= sum(t * model.x2_art_p[t, n2, i1, j1, k1] for t in model.T for i1 in model.I1 for j1 in model.J1 for k1 in model.K1) - \
             M * (1-sum(model.x2_ar_p[n2, i1, j1, k1] for i1 in model.I1 for j1 in model.J1 for k1 in model.K1))
model.Con97 = Constraint(model.N2, rule=Con97)

def Con98(model, m1,i2,j2,k2):
  return model.w2_ar_r[m1,i2,j2,k2] == sum(model.w2_art_r[t,m1,i2,j2,k2] for t in model.T)
model.Con98 = Constraint(model.M1, model.I2, model.J2, model.K2, rule=Con98)
def Con99(model, m2,i1,j1,k1):
  return model.z2_ar_p[m2,i1,j1,k1] == sum(model.z2_art_p[t,m2,i1,j1,k1] for t in model.T)
model.Con99 = Constraint(model.M2, model.I1, model.J1, model.K1, rule=Con99)
def Con100(model, m1):
  return model.t2m_imp_ar[m1] <= sum(t * model.w2_art_r[t,m1,i2,j2,k2] for t in model.T for i2 in model.I2 for j2 in model.J2 for k2 in model.K2) + \
         M * (1 - sum(model.w2_ar_r[m1,i2,j2,k2] for i2 in model.I2 for j2 in model.J2 for k2 in model.K2))
model.Con100 = Constraint(model.M1, rule=Con100)
def Con101(model, m1):
  return model.t2m_imp_ar[m1] >= sum(t * model.w2_art_r[t,m1,i2,j2,k2] for t in model.T for i2 in model.I2 for j2 in model.J2 for k2 in model.K2) - \
         M * (1 - sum(model.w2_ar_r[m1,i2,j2,k2] for i2 in model.I2 for j2 in model.J2 for k2 in model.K2))
model.Con101 = Constraint(model.M1, rule=Con101)
def Con102(model, m2):
  return model.t2m_exp_ar[m2] <= sum(t * model.z2_art_p[t,m2,i1,j1,k1] for t in model.T for i1 in model.I1 for j1 in model.J1 for k1 in model.K1) + \
         M * (1 - sum(model.z2_ar_p[m2,i1,j1,k1] for i1 in model.I1 for j1 in model.J1 for k1 in model.K1))
model.Con102 = Constraint(model.M2, rule=Con102)
def Con103(model, m2):
  return model.t2m_exp_ar[m2] >= sum(t * model.z2_art_p[t,m2,i1,j1,k1] for t in model.T for i1 in model.I1 for j1 in model.J1 for k1 in model.K1) - \
         M * (1 - sum(model.z2_ar_p[m2,i1,j1,k1] for i1 in model.I1 for j1 in model.J1 for k1 in model.K1))
model.Con103 = Constraint(model.M2, rule=Con103)

def Con104(model, n1,i2,j2,k2):
  return model.y2_ar_r[n1,i2,j2,k2] == sum(model.y2_let_r[t,n1,i2,j2,k2] for t in model.T)
model.Con104 = Constraint(model.N1, model.I2, model.J2, model.K2, rule=Con104)
def Con105(model, n2,i1,j1,k1):
  return model.x2_ar_p[n2,i1,j1,k1] == sum(model.x2_let_p[t,n2,i1,j1,k1] for t in model.T)
model.Con105 = Constraint(model.N2, model.I1, model.J1, model.K1, rule=Con105)
def Con106(model, n1):
  return model.t2n_imp_le[n1] <= sum(t * model.y2_let_r[t, n1, i2, j2, k2] for t in model.T for i2 in model.I2 for j2 in model.J2 for k2 in model.K2) + \
             M * (1-sum(model.y2_ar_r[n1, i2, j2, k2] for i2 in model.I2 for j2 in model.J2 for k2 in model.K2))
model.Con106 = Constraint(model.N1, rule=Con106)
def Con107(model, n1):
  return model.t2n_imp_le[n1] >= sum(t * model.y2_let_r[t, n1, i2, j2, k2] for t in model.T for i2 in model.I2 for j2 in model.J2 for k2 in model.K2) - \
             M * (1-sum(model.y2_ar_r[n1, i2, j2, k2] for i2 in model.I2 for j2 in model.J2 for k2 in model.K2))
model.Con107 = Constraint(model.N1, rule=Con107)
def Con108(model, n2):
  return model.t2n_exp_le[n2] <= sum(t * model.x2_let_p[t,n2,i1,j1,k1] for t in model.T for i1 in model.I1 for j1 in model.J1 for k1 in model.K1) + \
             M * (1-sum(model.x2_ar_p[n2, i1, j1, k1] for i1 in model.I1 for j1 in model.J1 for k1 in model.K1))
model.Con108 = Constraint(model.N2, rule=Con108)
def Con109(model, n2):
  return model.t2n_exp_le[n2] >= sum(t * model.x2_let_p[t,n2,i1,j1,k1] for t in model.T for i1 in model.I1 for j1 in model.J1 for k1 in model.K1) - \
             M * (1-sum(model.x2_ar_p[n2, i1, j1, k1] for i1 in model.I1 for j1 in model.J1 for k1 in model.K1))
model.Con109 = Constraint(model.N2, rule=Con109)

def Con110(model, m1,i2,j2,k2):
  return model.w2_ar_r[m1,i2,j2,k2] == sum(model.w2_let_r[t,m1,i2,j2,k2] for t in model.T)
model.Con110 = Constraint(model.M1, model.I2, model.J2, model.K2, rule=Con110)
def Con111(model, m2,i1,j1,k1):
  return model.z2_ar_p[m2,i1,j1,k1] == sum(model.z2_let_p[t,m2,i1,j1,k1] for t in model.T)
model.Con111 = Constraint(model.M2, model.I1, model.J1, model.K1, rule=Con111)
def Con112(model, m1):
  return model.t2m_imp_le[m1] <= sum(t * model.w2_let_r[t, m1, i2, j2, k2] for t in model.T for i2 in model.I2 for j2 in model.J2 for k2 in model.K2) + \
             M * (1-sum(model.w2_ar_r[m1, i2, j2, k2] for i2 in model.I2 for j2 in model.J2 for k2 in model.K2))
model.Con112 = Constraint(model.M1, rule=Con112)
def Con113(model, m1):
  return model.t2m_imp_le[m1] >= sum(t * model.w2_let_r[t, m1, i2, j2, k2] for t in model.T for i2 in model.I2 for j2 in model.J2 for k2 in model.K2) - \
             M * (1-sum(model.w2_ar_r[m1, i2, j2, k2] for i2 in model.I2 for j2 in model.J2 for k2 in model.K2))
model.Con113 = Constraint(model.M1, rule=Con113)
def Con114(model, m2):
  return model.t2m_exp_le[m2] <= sum(t * model.z2_let_p[t,m2,i1,j1,k1] for t in model.T for i1 in model.I1 for j1 in model.J1 for k1 in model.K1) + \
             M * (1-sum(model.z2_ar_p[m2, i1, j1, k1] for i1 in model.I1 for j1 in model.J1 for k1 in model.K1))
model.Con114 = Constraint(model.M2, rule=Con114)
def Con115(model, m2):
  return model.t2m_exp_le[m2] >= sum(t * model.z2_let_p[t,m2,i1,j1,k1] for t in model.T for i1 in model.I1 for j1 in model.J1 for k1 in model.K1) - \
             M * (1-sum(model.z2_ar_p[m2, i1, j1, k1] for i1 in model.I1 for j1 in model.J1 for k1 in model.K1))
model.Con115 = Constraint(model.M2, rule=Con115)

def Con116(model, t,i1,j1,k1):
    if t !=55:
            return model.O1[t,i1,j1,k1] + \
                   sum(model.y1_art_p[t,n1,i1,j1,k1] for n1 in model.N1) - sum(model.y1_let_p[t,n1,i1,j1,k1] for n1 in model.N1) \
                 + sum(model.x1_art_p[t,n2,i1,j1,k1] for n2 in model.N2) - sum(model.x1_let_p[t,n2,i1,j1,k1] for n2 in model.N2) \
                 + sum(model.x2_art_p[t,n2,i1,j1,k1] for n2 in model.N2) - sum(model.x2_let_p[t,n2,i1,j1,k1] for n2 in model.N2) \
                 - sum(model.w1_let_p[t,m1,i1,j1,k1] for m1 in model.M1) \
                 + sum(model.z2_art_p[t,m2,i1,j1,k1] for m2 in model.M2) - sum(model.z1_let_p[t,m2,i1,j1,k1] for m2 in model.M2) - sum(model.z2_let_p[t, m2, i1, j1, k1] for m2 in model.M2) \
                 == model.O1[t+1,i1,j1,k1]
    else:
            return Constraint.Skip
model.Con116 = Constraint(model.T, model.I1, model.J1, model.K1, rule=Con116)
def Con117(model, t,i1,j1,k1):
    if t !=55 :
            return sum(model.y1_art_p[t,n1,i1,j1,k1] for n1 in model.N1) + sum(model.x1_art_p[t,n2,i1,j1,k1] for n2 in model.N2) \
                  + sum(model.x2_art_p[t,n2,i1,j1,k1] for n2 in model.N2) + sum(model.z2_art_p[t,m2,i1,j1,k1] for m2 in model.M2) \
                  + sum(model.y1_let_p[t,n1,i1,j1,k1] for n1 in model.N1) + sum(model.x1_let_p[t,n2,i1,j1,k1] for n2 in model.N2) \
                  + sum(model.x2_let_p[t,n2,i1,j1,k1] for n2 in model.N2) + sum(model.w1_let_p[t,m1,i1,j1,k1] for m1 in model.M1) \
                  + sum(model.z1_let_p[t,m2,i1,j1,k1] for m2 in model.M2) + sum(model.z2_let_p[t, m2, i1, j1, k1] for m2 in model.M2) <= 1
    else:
            return Constraint.Skip
model.Con117 = Constraint(model.T, model.I1, model.J1, model.K1, rule=Con117)
def Con118(model, t,i2,j2,k2):
    if t !=55:
            return model.O2[t,i2,j2,k2] + \
                   sum(model.y1_art_r[t,n1,i2,j2,k2] for n1 in model.N1) + sum(model.y2_art_r[t,n1,i2,j2,k2] for n1 in model.N1) \
                 - sum(model.y1_let_r[t,n1,i2,j2,k2] for n1 in model.N1) - sum(model.y2_let_r[t,n1,i2,j2,k2] for n1 in model.N1) \
                 + sum(model.x1_art_r[t,n2,i2,j2,k2] for n2 in model.N2) - sum(model.x1_let_r[t,n2,i2,j2,k2] for n2 in model.N2) \
                 - sum(model.z1_let_r[t,m2,i2,j2,k2] for m2 in model.M2) \
                 + sum(model.w2_art_r[t,m1,i2,j2,k2] for m1 in model.M1) - sum(model.w1_let_r[t,m1,i2,j2,k2] for m1 in model.M1) - sum(model.w2_let_r[t, m1, i2, j2, k2] for m1 in model.M1) \
                 == model.O2[t+1,i2,j2,k2]         
    else:
             return Constraint.Skip
model.Con118 = Constraint(model.T, model.I2, model.J2, model.K2, rule=Con118)
def Con119(model, t,i2,j2,k2):
    if t !=55 :
            return sum(model.y1_art_r[t,n1,i2,j2,k2] for n1 in model.N1) + sum(model.y2_art_r[t,n1,i2,j2,k2] for n1 in model.N1) \
                 + sum(model.x1_art_r[t,n2,i2,j2,k2] for n2 in model.N2) + sum(model.w2_art_r[t,m1,i2,j2,k2] for m1 in model.M1) \
                 + sum(model.x1_let_r[t,n2,i2,j2,k2] for n2 in model.N2) + sum(model.y1_let_r[t,n1,i2,j2,k2] for n1 in model.N1) \
                 + sum(model.y2_let_r[t,n1,i2,j2,k2] for n1 in model.N1) + sum(model.z1_let_r[t,m2,i2,j2,k2] for m2 in model.M2) \
                 + sum(model.w1_let_r[t,m1,i2,j2,k2] for m1 in model.M1) + sum(model.w2_let_r[t, m1, i2, j2, k2] for m1 in model.M1) <= 1
    else:
             return Constraint.Skip
model.Con119 = Constraint(model.T, model.I2, model.J2, model.K2, rule=Con119)

def Con120(model,t,i1,j1,k1):
    if k1 != 2:
        return model.O1[t,i1,j1,k1] >= model.O1[t, i1,j1,k1+1]
    else:
        return Constraint.Skip
model.Con120 = Constraint(model.T, model.I1, model.J1, model.K1, rule=Con120)
def Con121(model, t, i2, j2, k2):
    if k2 != 2:
        return model.O2[t, i2, j2, k2] >= model.O2[t, i2, j2, k2+1]
    else:
        return Constraint.Skip
model.Con121 = Constraint(model.T, model.I2, model.J2, model.K2, rule=Con121)

def Con122(model, t,i1,j1):
    return sum(model.O1[t,i1,j1,k1] for k1 in model.K1) <= 2
model.Con122 = Constraint(model.T, model.I1, model.J1, rule=Con122)
def Con123(model, t, i2, j2):
    return sum(model.O2[t, i2, j2, k2] for k2 in model.K2) <= 2
model.Con123 = Constraint(model.T, model.I2, model.J2, rule=Con123)

def Con124_1(model,t):
    return sum(model.O1[t,i1,j1,k1] for i1 in model.I1 if 1<=i1<=2 for j1 in model.J1 if 1<=j1<=2 for k1 in model.K1) <= 2 * 2 * 2
model.Con124_1 = Constraint(model.T, rule=Con124_1)
def Con124_2(model,t):
    return sum(model.O1[t,i1,j1,k1] for i1 in model.I1 if 3<=i1<=4 for j1 in model.J1 if 1<=j1<=2 for k1 in model.K1) <= 2 * 2 * 2
model.Con124_2 = Constraint(model.T, rule=Con124_2)
def Con124_3(model,t):
    return sum(model.O1[t,i1,j1,k1] for i1 in model.I1 if 1<=i1<=2 for j1 in model.J1 if 3<=j1<=4 for k1 in model.K1) <= 2 * 2 * 2
model.Con124_3 = Constraint(model.T, rule=Con124_3)
def Con124_4(model,t):
    return sum(model.O1[t,i1,j1,k1] for i1 in model.I1 if 3<=i1<=4 for j1 in model.J1 if 3<=j1<=4 for k1 in model.K1) <= 2 * 2 * 2
model.Con124_4 = Constraint(model.T, rule=Con124_4)
def Con125_1(model,t):
    return sum(model.O2[t,i2,j2,k2] for i2 in model.I2 if 1<=i2<=2 for j2 in model.J2 if 1<=j2<=2 for k2 in model.K2) <= 2 * 2 * 2
model.Con125_1 = Constraint(model.T, rule=Con125_1)
def Con125_2(model,t):
    return sum(model.O2[t,i2,j2,k2] for i2 in model.I2 if 3<=i2<=4 for j2 in model.J2 if 1<=j2<=2 for k2 in model.K2) <= 2 * 2 * 2
model.Con125_2 = Constraint(model.T, rule=Con125_2)

#堆存偏好约束
def Con126(model):
  return sum(model.y1_ar_r[n1,i2,j2,k2] for n1 in model.N1 for i2 in model.I2 for j2 in model.J2 for k2 in model.K2) \
        >= g * (sum(model.y1_ar_p[n1,i1,j1,k1] for n1 in model.N1 for i1 in model.I1 for j1 in model.J1 for k1 in model.K1))
#            + sum(model.y1_ar_r[n1,i2,j2,k2] for n1 in model.N1 for j2 in model.J2notrail))
model.Con126 = Constraint(rule=Con126)
def Con127(model):
  return sum(model.x1_ar_p[n2,i1,j1,k1] for n2 in model.N2 for i1 in model.I1 for j1 in model.J1coast for k1 in model.K1) \
        >= g * (sum(model.x1_ar_p[n2,i1,j1,k1] for n2 in model.N2 for i1 in model.I1 for j1 in model.J1notcoast for k1 in model.K1)\
            + sum(model.x1_ar_r[n2,i2,j2,k2] for n2 in model.N2 for i2 in model.I2 for j2 in model.J2 for k2 in model.K2))
model.Con127 = Constraint(rule=Con127)

#目标函数计算
def Con128_1(model, b1):
  if b1 == 1:
     return model.F1[b1] == sum(model.y1_ar_p[n1,i1,j1,k1] for n1 in model.N1 for i1 in model.I1 if 1<=i1<=2 for j1 in model.J1 if 1<=j1<=2 for k1 in model.K1) \
                          + sum(model.x1_ar_p[n2,i1,j1,k1] for n2 in model.N2 for i1 in model.I1 if 1<=i1<=2 for j1 in model.J1 if 1<=j1<=2 for k1 in model.K1) \
                          + sum(model.x2_ar_p[n2,i1,j1,k1] for n2 in model.N2 for i1 in model.I1 if 1<=i1<=2 for j1 in model.J1 if 1<=j1<=2 for k1 in model.K1) \
                          + sum(model.z2_ar_p[m2,i1,j1,k1] for m2 in model.M2 for i1 in model.I1 if 1<=i1<=2 for j1 in model.J1 if 1<=j1<=2 for k1 in model.K1)    
  else:
     return Constraint.Skip
model.Con128_1 = Constraint(model.B1, rule=Con128_1)

def Con128_2(model, b1):
  if b1 == 2:
     return model.F1[b1] == sum(model.y1_ar_p[n1,i1,j1,k1] for n1 in model.N1 for i1 in model.I1 if 3<=i1<=4 for j1 in model.J1 if 1<=j1<=2 for k1 in model.K1) \
                          + sum(model.x1_ar_p[n2,i1,j1,k1] for n2 in model.N2 for i1 in model.I1 if 3<=i1<=4 for j1 in model.J1 if 1<=j1<=2 for k1 in model.K1) \
                          + sum(model.x2_ar_p[n2,i1,j1,k1] for n2 in model.N2 for i1 in model.I1 if 3<=i1<=4 for j1 in model.J1 if 1<=j1<=2 for k1 in model.K1) \
                          + sum(model.z2_ar_p[m2,i1,j1,k1] for m2 in model.M2 for i1 in model.I1 if 3<=i1<=4 for j1 in model.J1 if 1<=j1<=2 for k1 in model.K1)    
  else:
     return Constraint.Skip
model.Con128_2 = Constraint(model.B1, rule=Con128_2)
def Con128_3(model, b1):
  if b1 == 3:
     return model.F1[b1] == sum(model.y1_ar_p[n1,i1,j1,k1] for n1 in model.N1 for i1 in model.I1 if 1<=i1<=2 for j1 in model.J1 if 3<=j1<=4 for k1 in model.K1) \
                          + sum(model.x1_ar_p[n2,i1,j1,k1] for n2 in model.N2 for i1 in model.I1 if 1<=i1<=2 for j1 in model.J1 if 3<=j1<=4 for k1 in model.K1) \
                          + sum(model.x2_ar_p[n2,i1,j1,k1] for n2 in model.N2 for i1 in model.I1 if 1<=i1<=2 for j1 in model.J1 if 3<=j1<=4 for k1 in model.K1) \
                          + sum(model.z2_ar_p[m2,i1,j1,k1] for m2 in model.M2 for i1 in model.I1 if 1<=i1<=2 for j1 in model.J1 if 3<=j1<=4 for k1 in model.K1)    
  else:
     return Constraint.Skip
model.Con128_3 = Constraint(model.B1, rule=Con128_3)
def Con128_4(model, b1):
  if b1 == 4:
     return model.F1[b1] == sum(model.y1_ar_p[n1,i1,j1,k1] for n1 in model.N1 for i1 in model.I1 if 3<=i1<=4 for j1 in model.J1 if 3<=j1<=4 for k1 in model.K1) \
                          + sum(model.x1_ar_p[n2,i1,j1,k1] for n2 in model.N2 for i1 in model.I1 if 3<=i1<=4 for j1 in model.J1 if 3<=j1<=4 for k1 in model.K1) \
                          + sum(model.x2_ar_p[n2,i1,j1,k1] for n2 in model.N2 for i1 in model.I1 if 3<=i1<=4 for j1 in model.J1 if 3<=j1<=4 for k1 in model.K1) \
                          + sum(model.z2_ar_p[m2,i1,j1,k1] for m2 in model.M2 for i1 in model.I1 if 3<=i1<=4 for j1 in model.J1 if 3<=j1<=4 for k1 in model.K1)      
  else:
     return Constraint.Skip
model.Con128_4 = Constraint(model.B1, rule=Con128_4)
def Con129_1(model, b2):
  if b2 == 1:
     return model.F2[b2] == sum(model.y1_ar_r[n1,i2,j2,k2] for n1 in model.N1 for i2 in model.I2 if 1<=i2<=2 for j2 in model.J2 if 1<=j2<=2 for k2 in model.K2) \
                          + sum(model.x1_ar_r[n2,i2,j2,k2] for n2 in model.N2 for i2 in model.I2 if 1<=i2<=2 for j2 in model.J2 if 1<=j2<=2 for k2 in model.K2) \
                          + sum(model.y2_ar_r[n1,i2,j2,k2] for n1 in model.N1 for i2 in model.I2 if 1<=i2<=2 for j2 in model.J2 if 1<=j2<=2 for k2 in model.K2) \
                          + sum(model.w2_ar_r[m1,i2,j2,k2] for m1 in model.M1 for i2 in model.I2 if 1<=i2<=2 for j2 in model.J2 if 1<=j2<=2 for k2 in model.K2) 
  else:
     return Constraint.Skip
model.Con129_1 = Constraint(model.B2, rule=Con129_1)
def Con129_2(model, b2):
  if b2 == 2:
     return model.F2[b2] == sum(model.y1_ar_r[n1,i2,j2,k2] for n1 in model.N1 for i2 in model.I2 if 3<=i2<=4 for j2 in model.J2 if 1<=j2<=2 for k2 in model.K2) \
                          + sum(model.x1_ar_r[n2,i2,j2,k2] for n2 in model.N2 for i2 in model.I2 if 3<=i2<=4 for j2 in model.J2 if 1<=j2<=2 for k2 in model.K2) \
                          + sum(model.y2_ar_r[n1,i2,j2,k2] for n1 in model.N1 for i2 in model.I2 if 3<=i2<=4 for j2 in model.J2 if 1<=j2<=2 for k2 in model.K2) \
                          + sum(model.w2_ar_r[m1,i2,j2,k2] for m1 in model.M1 for i2 in model.I2 if 3<=i2<=4 for j2 in model.J2 if 1<=j2<=2 for k2 in model.K2) 
  else:
     return Constraint.Skip
model.Con129_2 = Constraint(model.B2, rule=Con129_2)

def Con130(model, b1):
  return model.Fmax >= model.F1[b1]
model.Con130 = Constraint(model.B1 ,rule=Con130)
def Con131(model, b2):
    return model.Fmax >= model.F2[b2]
model.Con131 = Constraint(model.B2, rule=Con131)
def Con132(model):
      return sum(model.delta1[b1] for b1 in model.B1) + sum(model.delta2[b2] for b2 in model.B2) >= 1
model.Con132 = Constraint(rule=Con132)
def Con133(model,b1):
      return model.Fmax - model.F1[b1] <= M * (1-model.delta1[b1])
model.Con133 = Constraint(model.B1, rule=Con133)
def Con134(model,b2):
      return model.Fmax - model.F2[b2] <= M * (1-model.delta2[b2])
model.Con134 = Constraint(model.B2, rule=Con134)
def Con135(model, b1):
      return model.Fmin <= model.F1[b1]
model.Con135 = Constraint(model.B1, rule=Con135)
def Con136(model, b2):
      return model.Fmin <= model.F2[b2]
model.Con136 = Constraint(model.B2, rule=Con136)
def Con137(model):
      return sum(model.delta3[b1] for b1 in model.B1) + sum(model.delta4[b2] for b2 in model.B2) >= 1
model.Con137 = Constraint(rule=Con137)
def Con138(model,b1):
      return model.F1[b1] - model.Fmin <= M * (1-model.delta3[b1])
model.Con138 = Constraint(model.B1, rule=Con138)
def Con139(model,b2):
      return model.F2[b2] - model.Fmin <= M * (1-model.delta4[b2])
model.Con139 = Constraint(model.B2, rule=Con139)

def Con140(model,i1,j1,k1,t):
  if t!= 55 and k1 != 2:
    return (1 - model.O1[t,i1,j1,k1+1]) + (1 - model.O1[t,i1,j1,k1]) + model.O1[t+1,i1,j1,k1+1] + model.O1[t+1,i1,j1,k1] <= 3 
  else: 
    return Constraint.Skip
model.Con140 = Constraint(model.I1,model.J1,model.K1,model.T,rule=Con140)

def Con141(model,i2,j2,k2,t):
  if t!=55 and k2 != 2:
    return (1 - model.O2[t,i2,j2,k2+1]) + (1 - model.O2[t,i2,j2,k2]) + model.O2[t+1,i2,j2,k2+1] + model.O2[t+1,i2,j2,k2] <= 3 
  else: 
    return Constraint.Skip
model.Con141 = Constraint(model.I2,model.J2,model.K2,model.T,rule=Con141)

def Con142(model,i1,j1,k1,t):
  if t != 55 and k1 != 2:
    return model.O1[t,i1,j1,k1+1] + model.O1[t,i1,j1,k1] + (1 - model.O1[t+1,i1,j1,k1+1]) + (1 - model.O1[t+1,i1,j1,k1]) <= 3 
  else: 
    return Constraint.Skip
model.Con142 = Constraint(model.I1,model.J1,model.K1,model.T,rule=Con142)

def Con143(model,i2,j2,k2,t):
 if t!= 55 and k2 != 2:
    return model.O2[t,i2,j2,k2+1] + model.O2[t,i2,j2,k2] + (1 - model.O2[t+1,i2,j2,k2+1]) + (1 - model.O2[t+1,i2,j2,k2]) <= 3 
 else: 
    return Constraint.Skip
model.Con143 = Constraint(model.I2,model.J2,model.K2,model.T,rule=Con143)

def Con144(model,n1):
  return model.Dn1[n1] == model.D1n1[n1] + model.D2n1[n1] + model.D3n1[n1]
model.Con144 = Constraint(model.N1, rule=Con144)
def Con145(model,n1):
  return model.D1n1[n1] == sum(model.y1_ar_p[n1,i1,j1,k1] * model.Dship_to_p[i1,j1] for i1 in model.I1 for j1 in model.J1 for k1 in model.K1) + \
                           sum(model.y1_ar_r[n1,i2,j2,k2] * model.Dship_to_r[i2,j2] for i2 in model.I2 for j2 in model.J2 for k2 in model.K2)
model.Con145 = Constraint(model.N1, rule=Con145)
def Con146(model,n1):
  return model.D2n1[n1] == sum(model.sita1[n1,i1,j1,k1] * model.Dp_to_train[i1,j1] for i1 in model.I1 for j1 in model.J1 for k1 in model.K1) + \
                           sum(model.y1_ar_r[n1,i2,j2,k2] * model.Dr_to_train[i2,j2] for i2 in model.I2 for j2 in model.J2 for k2 in model.K2) + \
                           sum(model.y2_ar_r[n1,i2,j2,k2] * model.Dr_to_train[i2,j2] for i2 in model.I2 for j2 in model.J2 for k2 in model.K2)
model.Con146 = Constraint(model.N1, rule=Con146)
def Con147(model,n1):
  return model.D3n1[n1] == sum(model.gamma1[n1,i1,j1,i2,j2] * model.Dp_to_r[i1,j1,i2,j2] for i1 in model.I1 for j1 in model.J1 for i2 in model.I2 for j2 in model.J2)  
model.Con147 = Constraint(model.N1, rule=Con147)


def Con148(model,n2):
  return model.Dn2[n2] == model.D1n2[n2] + model.D2n2[n2] + model.D3n2[n2]
model.Con148 = Constraint(model.N2, rule=Con148)
def Con149(model,n2):
  return model.D1n2[n2] == sum(model.x1_ar_r[n2,i2,j2,k2] * model.Dtrain_to_r[i2,j2] for i2 in model.I2 for j2 in model.J2 for k2 in model.K2) + \
                           sum(model.x1_ar_p[n2,i1,j1,k1] * model.Dtrain_to_p[i1,j1] for i1 in model.I1 for j1 in model.J1 for k1 in model.K1)
model.Con149 = Constraint(model.N2, rule=Con149)
def Con150(model,n2):
  return model.D2n2[n2] == sum(model.sita2[n2,i2,j2,k2] * model.Dr_to_ship[i2,j2] for i2 in model.I2 for j2 in model.J2 for k2 in model.K2) + \
                           sum(model.x1_ar_p[n2,i1,j1,k1] * model.Dp_to_ship[i1,j1] for i1 in model.I1 for j1 in model.J1 for k1 in model.K1) + \
                           sum(model.x2_ar_p[n2,i1,j1,k1] * model.Dp_to_ship[i1,j1] for i1 in model.I1 for j1 in model.J1 for k1 in model.K1)
model.Con150 = Constraint(model.N2, rule=Con150)
def Con151(model,n2):
  return model.D3n2[n2] == sum(model.gamma2[n2,i2,j2,i1,j1] * model.Dr_to_p[i2,j2,i1,j1] for i1 in model.I1 for j1 in model.J1 for i2 in model.I2 for j2 in model.J2) 
model.Con151 = Constraint(model.N2, rule=Con151)


def Con152(model,m1):
  return model.Dm1[m1] == model.D2m1[m1] + model.D3m1[m1]
model.Con152 = Constraint(model.M1, rule=Con152)
def Con153(model,m1):
  return model.D2m1[m1] == sum(model.sita3[m1,i1,j1,k1] * model.Dp_to_train[i1,j1] for i1 in model.I1 for j1 in model.J1 for k1 in model.K1) + \
                           sum(model.w1_liein_r[0,m1,i2,j2,k2] * model.Dr_to_train[i2,j2] for i2 in model.I2 for j2 in model.J2 for k2 in model.K2) + \
                           sum(model.w2_ar_r[m1,i2,j2,k2] * model.Dr_to_train[i2,j2] for i2 in model.I2 for j2 in model.J2 for k2 in model.K2)
model.Con153 = Constraint(model.M1, rule=Con153)
def Con154(model,m1):
  return model.D3m1[m1] == sum(model.gamma3[m1,i1,j1,i2,j2] * model.Dp_to_r[i1,j1,i2,j2] for i1 in model.I1 for j1 in model.J1 for i2 in model.I2 for j2 in model.J2)  
model.Con154 = Constraint(model.M1, rule=Con154)

def Con155(model,m2):
  return model.Dm2[m2] == model.D2m2[m2] + model.D3m2[m2]
model.Con155 = Constraint(model.M2, rule=Con155)
def Con156(model,m2):
  return model.D2m2[m2] == sum(model.sita4[m2,i2,j2,k2] * model.Dr_to_ship[i2,j2] for i2 in model.I2 for j2 in model.J2 for k2 in model.K2) + \
                           sum(model.z1_liein_p[0,m2,i1,j1,k1] * model.Dp_to_ship[i1,j1] for i1 in model.I1 for j1 in model.J1 for k1 in model.K1) + \
                           sum(model.z2_ar_p[m2,i1,j1,k1] * model.Dp_to_ship[i1,j1] for i1 in model.I1 for j1 in model.J1 for k1 in model.K1)
model.Con156 = Constraint(model.M2, rule=Con156)
def Con157(model,m2):
  return model.D3m2[m2] == sum(model.gamma4[m2,i2,j2,i1,j1] * model.Dr_to_p[i2,j2,i1,j1] for i1 in model.I1 for j1 in model.J1 for i2 in model.I2 for j2 in model.J2) 
model.Con157 = Constraint(model.M2, rule=Con157)
