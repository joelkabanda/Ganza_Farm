import csv, io, sqlite3, tempfile, os
from datetime import date, timedelta
from contextlib import closing
from flask import Blueprint, render_template, request, redirect, url_for, flash, g, send_file, abort, session
from database import get_db_connection, DATABASE
from auth import login_required, admin_required
bp=Blueprint('farm',__name__)

def day(name, future=False, optional=False):
    raw=request.form.get(name,'')
    if optional and not raw: return None
    d=date.fromisoformat(raw)
    if not future and d>date.today(): raise ValueError('Date cannot be in the future.')
    return d.isoformat()
def required(name):
    v=request.form.get(name,'').strip()
    if not v: raise ValueError('Complete all required fields.')
    return v
def amount():
    n=int(request.form.get('amount',''))
    if not 0<=n<=10**12: raise ValueError('Invalid amount.')
    return n
def save(action, endpoint):
    try:
        with closing(get_db_connection()) as c, c:
            c.execute('BEGIN IMMEDIATE'); action(c)
        flash('Record saved successfully.')
    except (ValueError, sqlite3.IntegrityError) as e: flash('Record not saved: '+str(e))
    except sqlite3.OperationalError: flash('Database busy or unavailable. Try again.')
    return redirect(url_for(endpoint))
def choices(c):
    return dict(cows=c.execute('SELECT * FROM cows ORDER BY tag_number').fetchall(), categories=c.execute('SELECT * FROM expense_categories ORDER BY category_name').fetchall(),today=date.today().isoformat())
@bp.route('/cows',methods=['GET','POST'])
@login_required
def cows():
    if request.method=='POST':
        def action(c):
            c.execute('INSERT INTO cows(tag_number,cow_name,breed,date_of_birth,registered_by) VALUES(?,?,?,?,?)',(required('tag_number'),required('cow_name'),request.form.get('breed',''),day('date_of_birth',optional=True),g.user['user_id']))
        return save(action,'farm.cows')
    with closing(get_db_connection()) as c: return render_template('cows.html',**choices(c))
@bp.post('/cows/<int:id>/status')
@login_required
def cow_status(id):
    def action(c):
        status=required('status')
        if status not in ('active','sold','deceased'): raise ValueError('Invalid status')
        c.execute('UPDATE cows SET status=? WHERE cow_id=?',(status,id))
    return save(action,'farm.cows')
@bp.route('/expenses',methods=['GET','POST'])
@login_required
def expenses():
    if request.method=='POST':
        def action(c):
            cat=int(required('category_id')); cow=request.form.get('cow_id') or None
            category=c.execute('SELECT category_name FROM expense_categories WHERE category_id=?',(cat,)).fetchone()
            if cow and category and category[0]=='Treatment': raise ValueError('Use Cow Treatments for individual treatment costs.')
            c.execute('INSERT INTO expenses(expense_date,category_id,cow_id,description,amount,recorded_by) VALUES(?,?,?,?,?,?)',(day('expense_date'),cat,cow,required('description'),amount(),g.user['user_id']))
        return save(action,'farm.expenses')
    with closing(get_db_connection()) as c: return render_template('expenses.html',rows=c.execute('SELECT v.*, e.recorded_by AS owner_id FROM v_farm_expenses v JOIN expenses e USING(expense_id) ORDER BY v.expense_date DESC,v.expense_id DESC').fetchall(),**choices(c))
@bp.route('/treatments',methods=['GET','POST'])
@login_required
def treatments():
    if request.method=='POST':
        def action(c):
            d=day('expense_date'); next_day=day('next_visit_date',future=True,optional=True)
            if next_day and next_day<d: raise ValueError('Next visit must follow treatment date.')
            diagnosis=required('diagnosis'); treatment=required('treatment_given')
            cat=c.execute("SELECT category_id FROM expense_categories WHERE category_name='Treatment'").fetchone()
            if not cat: raise ValueError('Treatment category missing; run init_db.py.')
            eid=c.execute('INSERT INTO expenses(expense_date,category_id,cow_id,description,amount,recorded_by) VALUES(?,?,?,?,?,?)',(d,cat[0],int(required('cow_id')),diagnosis+' — '+treatment,amount(),g.user['user_id'])).lastrowid
            c.execute('INSERT INTO cow_treatments(expense_id,diagnosis,treatment_given,veterinarian,next_visit_date,notes) VALUES(?,?,?,?,?,?)',(eid,diagnosis,treatment,request.form.get('veterinarian',''),next_day,request.form.get('notes','')))
        return save(action,'farm.treatments')
    with closing(get_db_connection()) as c: return render_template('treatments.html',rows=c.execute('SELECT v.*, e.recorded_by AS owner_id FROM v_cow_treatments v JOIN cow_treatments t USING(treatment_id) JOIN expenses e USING(expense_id) ORDER BY v.treatment_date DESC,v.treatment_id DESC').fetchall(),**choices(c))
def period():
    anchor=date.fromisoformat(request.args.get('date',date.today().isoformat())); p=request.args.get('period','monthly')
    if p=='daily': start=end=anchor
    elif p=='weekly': start=anchor-timedelta(days=anchor.weekday()); end=start+timedelta(days=6)
    elif p=='monthly':
        start=anchor.replace(day=1); end=(start.replace(day=28)+timedelta(days=4)).replace(day=1)-timedelta(days=1)
    elif p=='yearly': start=anchor.replace(month=1,day=1); end=anchor.replace(month=12,day=31)
    else: raise ValueError('Invalid period')
    return p,anchor.isoformat(),start.isoformat(),end.isoformat()
def export(title,headers,rows,fmt):
    if fmt=='csv':
        out=io.StringIO(); w=csv.writer(out); w.writerow(headers)
        for row in rows: w.writerow([("'"+v if isinstance(v,str) and v.lstrip().startswith(('=','+','-','@')) else v) for v in row])
        return send_file(io.BytesIO(out.getvalue().encode('utf-8-sig')),mimetype='text/csv',as_attachment=True,download_name=title+'.csv')
    if fmt!='pdf': abort(400)
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from xml.sax.saxutils import escape
    out=io.BytesIO(); styles=getSampleStyleSheet(); doc=SimpleDocTemplate(out,pagesize=landscape(A4),leftMargin=30,rightMargin=30)
    data=[[Paragraph(escape(str(v if v is not None else '')),styles['BodyText']) for v in row] for row in [headers,*rows]]
    table=Table(data,colWidths=[(landscape(A4)[0]-60)/len(headers)]*len(headers),repeatRows=1); table.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#dcebdc')),('GRID',(0,0),(-1,-1),.3,colors.grey),('VALIGN',(0,0),(-1,-1),'TOP')]))
    doc.build([Paragraph('GANZA Farm — '+escape(title),styles['Title']),Spacer(1,12),table]); out.seek(0)
    return send_file(out,mimetype='application/pdf',as_attachment=True,download_name=title+'.pdf')
@bp.get('/reports')
@login_required
def reports():
    try: p,anchor,start,end=period()
    except (ValueError,OverflowError): abort(400)
    with closing(get_db_connection()) as c:
        c.execute('BEGIN')
        rows=c.execute('SELECT * FROM v_financial_report WHERE transaction_date BETWEEN ? AND ? ORDER BY transaction_date',(start,end)).fetchall()
        activity = c.execute("""
            SELECT withdrawal_date AS date, 'Boss withdrawal' AS type, amount AS amount,
                   signer_name AS signed_by, COALESCE(note,'') AS details, signed_at AS recorded_at
            FROM boss_withdrawals WHERE withdrawal_date BETWEEN ? AND ?
            UNION ALL
            SELECT reset_date, 'Accounting reset', closing_balance, signer_name,
                   note || ' | Income: ' || closing_income || '; Expenses: ' || closing_expenses ||
                   '; Cups: ' || closing_cups || '; Withdrawals: ' || closing_withdrawals,
                   reset_at
            FROM accounting_resets WHERE reset_date BETWEEN ? AND ?
            UNION ALL
            SELECT deletion_date, 'Entry deleted', original_amount, actor_name,
                   entry_type || ' #' || entry_id || ' | ' || details, deleted_at
            FROM entry_deletions WHERE deletion_date BETWEEN ? AND ?
            ORDER BY date, recorded_at, type
        """, (start,end,start,end,start,end)).fetchall()
    headers=['Date','Cups','Income (UGX)','Expenses (UGX)','Operating profit (UGX)','Withdrawals (UGX)','Net after withdrawals (UGX)']
    activity_headers=['Date','Action','Amount / closing balance (UGX)','Recorded / signed by','Details','Recorded at (UTC)']
    totals=[sum(r[i] for r in rows) for i in range(1,len(headers))]
    if request.args.get('format'):
        if request.args.get('section') == 'activity':
            return export('Accounting activity '+start+' to '+end,activity_headers,[list(r) for r in activity],request.args['format'])
        return export('Financial report '+start+' to '+end,headers,[list(r) for r in rows]+[['TOTAL',*totals]],request.args['format'])
    return render_template('reports.html',rows=rows,headers=headers,totals=totals,period=p,anchor=anchor,start=start,end=end,activity=activity,activity_headers=activity_headers)
@bp.get('/cows/<int:id>')
@login_required
def cow_detail(id):
    with closing(get_db_connection()) as c:
        cow=c.execute('SELECT * FROM cows WHERE cow_id=?',(id,)).fetchone()
        if not cow: abort(404)
        expenses=c.execute('SELECT e.expense_date,k.category_name,e.description,e.amount FROM expenses e JOIN expense_categories k USING(category_id) WHERE cow_id=? ORDER BY expense_date DESC',(id,)).fetchall()
        treatments=c.execute('SELECT treatment_date,diagnosis,treatment_given,veterinarian,next_visit_date,notes,treatment_cost FROM v_cow_treatments WHERE cow_id=? ORDER BY treatment_date DESC',(id,)).fetchall()
    total=sum(r[3] for r in expenses)
    if request.args.get('format'):
        rows=[[r[0],r[1],r[2],r[3],'','',''] for r in expenses]+[[r[0],'Treatment detail',r[1]+' — '+r[2],'Included above',r[3],r[4],r[5]] for r in treatments]+[['TOTAL','','',total,'','','']]
        return export('Cow '+str(id)+' report',['Date','Category','Description','Cost UGX','Vet','Next visit','Notes'],rows,request.args['format'])
    return render_template('cow_detail.html',cow=cow,expenses=expenses,treatments=treatments,total=total)
@bp.route('/backup',methods=['GET','POST'])
@admin_required
def backup():
    if request.method=='POST':
        with tempfile.TemporaryDirectory() as tmp:
            path=os.path.join(tmp,'backup.db')
            with closing(get_db_connection()) as src, closing(sqlite3.connect(path)) as dst: src.backup(dst)
            with open(path,'rb') as f: data=f.read()
        return send_file(io.BytesIO(data),as_attachment=True,download_name='GANZA-'+date.today().isoformat()+'.db',mimetype='application/octet-stream')
    return render_template('backup.html')
