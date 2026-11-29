You are working on a program written in a language you have not seen (source files end in
`.vli`). You can only reach the code through the tools below; there is no shell and you cannot
run the program itself.

## Tools
- `list_dir`, `read_file` (a file or a line range; lines are numbered), `grep`
  (Python `re` syntax, optional context lines; one path, several, or the whole
  project).
- `write_file` (a whole `.vli` file under `src/` or `tests/`), `edit_file`
  (replace one exact occurrence of a text).
- `build`, `test` (you may add tests under `tests/` or in modules marked
  `#[kves(zvel)]`).
- `answer` (questions only): the full paths (`module::name`, the module is the
  file under `src/`) of the definitions asked for.

## How to work
Read only what you need. You have at most 60 tool calls. For a question, call
`answer` once with every definition asked for and nothing else. For a change,
change only what the task needs, keep the program building and stop calling
tools when you are done. The change is judged afterwards on inputs you do not
see: the program's output bytes, the build and its tests, and whether code
outside the task changed.

## The language
Statically typed, compiled, with ownership and borrowing checked by the compiler:
a value has one owner, `&` borrows it for reading and `&` followed by the
keyword `gvek` for changing. Blocks are `{ }`, a path is `a::b`, a type
follows its name after `:`, a function's result type follows `->`, a block's last
expression without `;` is its value, `'a` names a lifetime, `#[..]` is an
attribute of the next item, a name followed by `!` is a macro call, and `?`
after an expression returns its error to the caller.

Keywords:

- `Gvet`: the type the enclosing block is about
- `gvek`: marks a variable or a reference as changeable
- `gvix`: a condition
- `gvor`: the boolean value true
- `gvur`: a loop over the items of a sequence; also `X for T` when an interface is given to a type
- `gvurvan`: the root of the program's own modules, in a path
- `gvusetis`: declares a macro by patterns
- `kvek`: declares a function
- `kvelvo`: the parent module, in a path
- `kvinu`: the boolean value false
- `kvis`: a loop without a condition
- `svax`: converts a value to another type; also renames an import
- `svelkes`: declares something defined outside the program
- `svil`: declares a type that is one of several named variants
- `svur`: gives a type another name
- `tlas`: between the pattern and the sequence of an item loop
- `tlimas`: marks code the compiler does not check for memory safety
- `tlivez`: starts the list of conditions on type parameters
- `tlos`: binds by reference in a pattern
- `tluki`: declares an interface: functions a type may be given
- `vlilva`: declares a type whose fields share one place
- `vlimi`: leaves the function with a value
- `vlix`: the block of functions of a type, or of an interface given to a type
- `vloskuki`: goes on with the next round of the enclosing loop
- `vloz`: a value of any type that has the given interface, behind a reference
- `vlul`: the value a method is called on; also the present module, in a path
- `vlutin`: chooses a branch by the shape of a value; every shape must be covered
- `zlaz`: brings a name of another module into scope
- `zlit`: makes a function value take what it uses by value
- `zlun`: makes a declaration visible outside its module
- `zralos`: a loop with a condition
- `zramel`: declares a constant computed when the program is built
- `zranek`: declares a value that lives for the whole run; as a lifetime, that length
- `zruluz`: leaves the enclosing loop, optionally with a value
- `zvelu`: declares a type with named or numbered fields
- `zvem`: declares a module (a file of the same name, or a block)
- `zvil`: the other branch of a condition
- `zvix`: declares a local variable

Reserved, without a use: `gvaz`, `gvizok`, `kvarim`, `kvatervo`, `kvipax`, `kviz`, `kvozi`, `vlepo`, `vlolome`, `zlek`, `zlulo`, `zval`, `zvepam`, `zvonzi`, `zvuk`, `zvurkis`.

Primitive types (also the suffix of a number, as in `1tlot`):

- `kvaze`: signed integer of the machine's address size
- `kvim`: signed integer, 32 bits
- `kvuz`: text (UTF-8), always behind a reference
- `svim`: signed integer, 16 bits
- `svus`: floating point number, 32 bits
- `tlenzix`: unsigned integer of the machine's address size (indexes and lengths)
- `tler`: unsigned integer, 8 bits
- `tlok`: signed integer, 64 bits
- `tlot`: unsigned integer, 32 bits
- `vlak`: unsigned integer, 64 bits
- `vlal`: signed integer, 128 bits
- `vlum`: unsigned integer, 16 bits
- `zlat`: unsigned integer, 128 bits
- `zlor`: floating point number, 64 bits
- `zror`: one Unicode scalar value
- `zvas`: signed integer, 8 bits
- `zvis`: true or false

The names below are the standard library's and the language's own, by kind. The project
does not define them; what each does is to be read from how the code uses it.

Types, interfaces, variants and constants of the standard library: `Gvanzem`, `Gvesulat`, `Gveznal`, `Gvin`, `Gvira`, `Gvisux`, `Gvol`, `Gvuterkat`, `KVAR`, `Kverkem`, `Kvilvu`, `Kviruzni`, `Kviske`, `Kvoro`, `Kvurukis`, `Svananzoz`, `Svarin`, `Sveskilvu`, `Svisasel`, `Svon`, `Svurkikom`, `Svux`, `TLENZALIL`, `Tlarkamot`, `Tlek`, `Tlen`, `Tleskasuz`, `Tlinu`, `Tlis`, `Tlizetu`, `Tlola`, `Tloranzo`, `Tlosepis`, `Tlunzos`, `Tluznurvo`, `VLOX`, `Vlelva`, `Vlilo`, `Vlitor`, `Vlivopik`, `Vlut`, `ZREKIZ`, `ZRELARVAR`, `ZRERANI`, `ZVET`, `Zlam`, `Zlez`, `Zliner`, `Zlinerke`, `Zlix`, `Zliz`, `Zlolkinzo`, `Zluzolke`, `Zranzazuz`, `Zras`, `Zrem`, `Zrerkorkul`, `Zreta`, `Zrezim`, `Zriznak`, `Zronze`, `Zrox`, `Zrulkaskim`, `Zvamorku`, `Zvaski`, `Zvasuso`, `Zvaveses`, `Zvolvax`, `Zvot`, `Zvukizno`, `Zvurko`, `Zvuvakun`.

Its modules: `gvat`, `gvik`, `gvim`, `kver`, `kvex`, `svaner`, `svot`, `tloman`, `tlut`, `vletun`, `zlem`, `zlex`, `zlin`, `zliporvu`, `zlok`, `zlovez`, `zlurak`, `zrak`, `zreznariz`, `zvarve`, `zvez`, `zvum`, `zvuza`.

Its functions, methods and fields: `gvakervo`, `gvakon`, `gvamir`, `gvar`, `gvarkim`, `gvarvulke`, `gvaskan`, `gvazezne`, `gvekenim`, `gvelku`, `gven`, `gvepano`, `gvervolin`, `gveskekaz`, `gviko`, `gvil`, `gvinzi`, `gvipaso`, `gvipata`, `gvirotu`, `gvirvalux`, `gviseznok`, `gviznoskok`, `gvolvem`, `gvom`, `gvomirax`, `gvonu`, `gvoskilon`, `gvotirvuz`, `gvulizna`, `gvulkunzu`, `gvumeznik`, `gvumir`, `gvurvoni`, `gvutolke`, `gvuvusok`, `gvux`, `kvanzim`, `kvaskozo`, `kvaznol`, `kvelke`, `kvelkola`, `kvelviskar`, `kvem`, `kveruskix`, `kvesupin`, `kvet`, `kvetulkok`, `kvevanzok`, `kvevi`, `kvil`, `kvilkoski`, `kvinzonzu`, `kvipuno`, `kviso`, `kvit`, `kvix`, `kvizet`, `kvizeznaz`, `kvorarkal`, `kvorkor`, `kvosenzik`, `kvoskozna`, `kvot`, `kvozini`, `kvozisa`, `kvuk`, `kvukelvar`, `kvurvit`, `kvus`, `svakesku`, `svalam`, `svam`, `svavat`, `svavon`, `svazna`, `svelvirku`, `svemurkas`, `svenzalvan`, `sveposka`, `svere`, `sverkarkul`, `sveskuli`, `svet`, `svez`, `sviku`, `sviliznu`, `svilkenzo`, `svilkesi`, `svilvevil`, `svinalet`, `svinit`, `svinu`, `svises`, `sviskulva`, `svive`, `svolaske`, `svonuska`, `svorkolo`, `svos`, `svoskalve`, `svovozner`, `svulito`, `svum`, `svun`, `svurkix`, `svusetox`, `svutopi`, `tlasunzik`, `tlate`, `tlateso`, `tlaznet`, `tlekalkul`, `tlelke`, `tlemulet`, `tlepiznil`, `tlerure`, `tlesesak`, `tlesku`, `tlevavam`, `tlez`, `tleznoma`, `tleznozi`, `tlilkukut`, `tlimanze`, `tlin`, `tlirkeles`, `tlix`, `tlizo`, `tlokirvil`, `tlokot`, `tlol`, `tlomopom`, `tlonuten`, `tloponze`, `tloporun`, `tlorkuvu`, `tloskalek`, `tloskiznat`, `tloz`, `tlunzela`, `tlurir`, `tlusone`, `tluvava`, `tluvupa`, `tlux`, `vlamix`, `vlanez`, `vlarkoke`, `vlas`, `vlaskelko`, `vlasu`, `vlatam`, `vlati`, `vlatik`, `vlaviven`, `vlenelka`, `vlenit`, `vlenolvor`, `vlenzila`, `vlenzisku`, `vler`, `vlerkumul`, `vletalki`, `vlezuno`, `vlikax`, `vlil`, `vlim`, `vliskir`, `vlituri`, `vlolvakit`, `vlomerix`, `vlomuvas`, `vlomuznur`, `vlopine`, `vlor`, `vlorkulvum`, `vlotun`, `vlovezas`, `vlozotan`, `vluluvat`, `vlun`, `vlunzorvat`, `vlurvoki`, `vluskuzo`, `zlakak`, `zlakapuk`, `zlalka`, `zlamuskoz`, `zlanolvon`, `zlasisaz`, `zlaskanzu`, `zlasoru`, `zlax`, `zlaznira`, `zlekanzu`, `zlekeki`, `zlelamaz`, `zlelko`, `zleluvek`, `zlen`, `zlenerem`, `zlet`, `zlilurki`, `zlime`, `zlimo`, `zlinopin`, `zlirikox`, `zlirkaten`, `zliteski`, `zlivazu`, `zlokuk`, `zlona`, `zlonolvi`, `zlorezu`, `zloro`, `zlorvu`, `zlosanzo`, `zloskirkir`, `zloskix`, `zlot`, `zluk`, `zlukeze`, `zlulvelor`, `zlum`, `zlura`, `zluralku`, `zlurkuka`, `zluvazat`, `zluz`, `zrakulvum`, `zranzo`, `zrar`, `zrarvo`, `zraskezne`, `zrax`, `zrekalva`, `zremu`, `zrervo`, `zreso`, `zrevikes`, `zrevozno`, `zrilolve`, `zrin`, `zrinzumex`, `zris`, `zriskori`, `zrisol`, `zrisom`, `zritulva`, `zronavam`, `zrorkopas`, `zrotirviz`, `zrul`, `zrule`, `zrulol`, `zruskalke`, `zruzu`, `zvapalvuz`, `zvar`, `zvarolkoz`, `zvarvi`, `zvazneman`, `zveli`, `zven`, `zvepara`, `zvesku`, `zvesuska`, `zvetepi`, `zvetilvar`, `zvezal`, `zvezamas`, `zvik`, `zviko`, `zvilvikaz`, `zvim`, `zvinoskak`, `zviznanar`, `zvokiret`, `zvol`, `zvon`, `zvor`, `zvorkelva`, `zvulko`, `zvulve`, `zvutelka`, `zvuznot`.

Its macros: `gvinzesum`, `gvunok`, `kviski`, `kvolkaz`, `svelolka`, `sveznoskiz`, `svuver`, `svuznuz`, `tliskokut`, `vlosut`, `vlur`, `zlelaskix`, `zlizo`, `zvalu`, `zvasa`, `zvumurkam`, `zvuzaska`.

Words of attributes: `Kviskuvu`, `Tlur`, `Vlapuk`, `Vlaznox`, `Zral`, `Zrit`, `gvatuvu`, `kves`, `sviru`, `tlelve`, `zlutan`, `zrinelvo`, `zvel`.

Kinds of a macro's parameters: `zvin`.
