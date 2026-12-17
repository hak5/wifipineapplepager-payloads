# iss.awk - orbit propagator and pass predictor for the ISS Overhead payload.
#
# A near-earth SGP4 implementation (after Vallado et al., "Revisiting Spacetrack
# Report #3", 2006; WGS-72 constants) in portable awk, written for the BusyBox awk
# on the WiFi Pineapple Pager. Only orbits with a period under 225 minutes are
# supported, which covers the ISS and everything else in low earth orbit.
#
# Usage: awk -f iss.awk -v mode=MODE [-v name=value ...] TLEFILE
#   mode=check    validate the TLE           -> "OK <epoch unix> <catalog nr>" | "BAD <why>"
#   mode=passes   -v lat= -v lon= [-v alt_m=] -v t0=<unix> [-v hours=48] [-v minel=10]
#                 [-v sunmax=-6]             -> one "PASS ..." line per pass (see below)
#   mode=now      -v lat= -v lon= -v t0=     -> "NOW el az range sublat sublon height sunlit sunalt"
#   mode=teme     -v tlist="0,10,720"        -> "TEME <minutes since epoch> x y z"  (km)
#
# PASS aos tmax los maxel az_aos az_max az_los visible
#   aos/tmax/los  unix seconds: rises above minel, highest point, drops below minel
#   visible       1 when, at some point in the pass, the station is in sunlight while
#                 the sun is at least |sunmax| degrees below the observer's horizon

function abs(x) { return x < 0 ? -x : x }
function asin(x) { if (x > 1) x = 1; if (x < -1) x = -1; return atan2(x, sqrt(1 - x * x)) }
function mod2pi(x) { x = x - int(x / TWOPI) * TWOPI; if (x < 0) x += TWOPI; return x }

function tle_checksum(l,    i, c, s) {
	s = 0
	for (i = 1; i <= 68; i++) {
		c = substr(l, i, 1)
		if (c ~ /[0-9]/) s += c
		else if (c == "-") s += 1
	}
	return s % 10
}

# days from 1970-01-01 to January 1st of year y (valid 1970-2099)
function days_to_year(y) { return (y - 1970) * 365 + int((y - 1969) / 4) }

function parse_tle(l1, l2,    yr, doy, mant, sgn) {
	if (length(l1) < 69 || length(l2) < 69) return "line too short"
	if (substr(l1, 1, 2) != "1 " || substr(l2, 1, 2) != "2 ") return "not a two-line element set"
	if (tle_checksum(l1) != substr(l1, 69, 1) + 0) return "checksum failed on line 1"
	if (tle_checksum(l2) != substr(l2, 69, 1) + 0) return "checksum failed on line 2"
	if (substr(l1, 3, 5) != substr(l2, 3, 5)) return "catalog numbers differ"
	CATNR = substr(l1, 3, 5) + 0
	yr = substr(l1, 19, 2) + 0
	yr += (yr < 57) ? 2000 : 1900
	doy = substr(l1, 21, 12) + 0
	EPOCH = (days_to_year(yr) + doy - 1) * 86400
	sgn = (substr(l1, 54, 1) == "-") ? -1 : 1
	mant = substr(l1, 55, 5) + 0
	BSTAR = sgn * mant * 1e-5 * 10 ^ (substr(l1, 60, 2) + 0)
	INCLO = substr(l2, 9, 8) * DEG
	NODEO = substr(l2, 18, 8) * DEG
	ECCO = ("0." substr(l2, 27, 7)) + 0
	ARGPO = substr(l2, 35, 8) * DEG
	MO = substr(l2, 44, 8) * DEG
	NO_KOZAI = substr(l2, 53, 11) * TWOPI / 1440
	if (NO_KOZAI <= 0) return "mean motion is zero"
	if (TWOPI / NO_KOZAI >= 225) return "deep-space orbit (period over 225 min) is not supported"
	return ""
}

function sgp4init(    ss, qzms2t, eccsq, omeosq, rteosq, cosio2, ak, d1, del, adel, ao, sinio, po,
		con42, posq, rp, sfour, qzms24, perige, pinvsq, tsi, etasq, eeta, psisq, coef, coef1,
		cc2, cc3, cosio4, temp1, temp2, temp3, xhdot1, cc1sq, temp, q) {
	ss = 78.0 / RE + 1.0
	q = (120.0 - 78.0) / RE
	qzms2t = q * q * q * q

	eccsq = ECCO * ECCO
	omeosq = 1.0 - eccsq
	rteosq = sqrt(omeosq)
	COSIO = cos(INCLO)
	cosio2 = COSIO * COSIO
	ak = (XKE / NO_KOZAI) ^ X2O3
	d1 = 0.75 * J2 * (3.0 * cosio2 - 1.0) / (rteosq * omeosq)
	del = d1 / (ak * ak)
	adel = ak * (1.0 - del * del - del * (1.0 / 3.0 + 134.0 * del * del / 81.0))
	del = d1 / (adel * adel)
	NO = NO_KOZAI / (1.0 + del)
	ao = (XKE / NO) ^ X2O3
	sinio = sin(INCLO)
	po = ao * omeosq
	con42 = 1.0 - 5.0 * cosio2
	CON41 = -con42 - cosio2 - cosio2
	posq = po * po
	rp = ao * (1.0 - ECCO)

	ISIMP = (rp < 220.0 / RE + 1.0) ? 1 : 0
	sfour = ss
	qzms24 = qzms2t
	perige = (rp - 1.0) * RE
	if (perige < 156.0) {
		sfour = perige - 78.0
		if (perige < 98.0) sfour = 20.0
		q = (120.0 - sfour) / RE
		qzms24 = q * q * q * q
		sfour = sfour / RE + 1.0
	}
	pinvsq = 1.0 / posq
	tsi = 1.0 / (ao - sfour)
	ETA = ao * ECCO * tsi
	etasq = ETA * ETA
	eeta = ECCO * ETA
	psisq = abs(1.0 - etasq)
	coef = qzms24 * tsi * tsi * tsi * tsi
	coef1 = coef / (psisq ^ 3.5)
	cc2 = coef1 * NO * (ao * (1.0 + 1.5 * etasq + eeta * (4.0 + etasq)) + 0.375 * J2 * tsi / psisq * CON41 * (8.0 + 3.0 * etasq * (8.0 + etasq)))
	CC1 = BSTAR * cc2
	cc3 = 0.0
	if (ECCO > 1.0e-4) cc3 = -2.0 * coef * tsi * J3OJ2 * NO * sinio / ECCO
	X1MTH2 = 1.0 - cosio2
	CC4 = 2.0 * NO * coef1 * ao * omeosq * (ETA * (2.0 + 0.5 * etasq) + ECCO * (0.5 + 2.0 * etasq) - J2 * tsi / (ao * psisq) * (-3.0 * CON41 * (1.0 - 2.0 * eeta + etasq * (1.5 - 0.5 * eeta)) + 0.75 * X1MTH2 * (2.0 * etasq - eeta * (1.0 + etasq)) * cos(2.0 * ARGPO)))
	CC5 = 2.0 * coef1 * ao * omeosq * (1.0 + 2.75 * (etasq + eeta) + eeta * etasq)
	cosio4 = cosio2 * cosio2
	temp1 = 1.5 * J2 * pinvsq * NO
	temp2 = 0.5 * temp1 * J2 * pinvsq
	temp3 = -0.46875 * J4 * pinvsq * pinvsq * NO
	MDOT = NO + 0.5 * temp1 * rteosq * CON41 + 0.0625 * temp2 * rteosq * (13.0 - 78.0 * cosio2 + 137.0 * cosio4)
	ARGPDOT = -0.5 * temp1 * con42 + 0.0625 * temp2 * (7.0 - 114.0 * cosio2 + 395.0 * cosio4) + temp3 * (3.0 - 36.0 * cosio2 + 49.0 * cosio4)
	xhdot1 = -temp1 * COSIO
	NODEDOT = xhdot1 + (0.5 * temp2 * (4.0 - 19.0 * cosio2) + 2.0 * temp3 * (3.0 - 7.0 * cosio2)) * COSIO
	OMGCOF = BSTAR * cc3 * cos(ARGPO)
	XMCOF = 0.0
	if (ECCO > 1.0e-4) XMCOF = -X2O3 * coef * BSTAR / eeta
	NODECF = 3.5 * omeosq * xhdot1 * CC1
	T2COF = 1.5 * CC1
	if (abs(COSIO + 1.0) > 1.5e-12)
		XLCOF = -0.25 * J3OJ2 * sinio * (3.0 + 5.0 * COSIO) / (1.0 + COSIO)
	else
		XLCOF = -0.25 * J3OJ2 * sinio * (3.0 + 5.0 * COSIO) / 1.5e-12
	AYCOF = -0.5 * J3OJ2 * sinio
	q = 1.0 + ETA * cos(MO)
	DELMO = q * q * q
	SINMAO = sin(MO)
	X7THM1 = 7.0 * cosio2 - 1.0
	D2 = 0; D3 = 0; D4 = 0; T3COF = 0; T4COF = 0; T5COF = 0
	if (ISIMP != 1) {
		cc1sq = CC1 * CC1
		D2 = 4.0 * ao * tsi * cc1sq
		temp = D2 * tsi * CC1 / 3.0
		D3 = (17.0 * ao + sfour) * temp
		D4 = 0.5 * temp * ao * tsi * (221.0 * ao + 31.0 * sfour) * CC1
		T3COF = D2 + 2.0 * cc1sq
		T4COF = 0.25 * (3.0 * D3 + CC1 * (12.0 * D2 + 10.0 * cc1sq))
		T5COF = 0.2 * (3.0 * D4 + 12.0 * CC1 * D3 + 6.0 * D2 * D2 + 15.0 * cc1sq * (2.0 * D2 + cc1sq))
	}
}

# propagate to t minutes after the TLE epoch; sets RX RY RZ (km, TEME frame).
# returns 0, or an error number when the orbit has decayed or the elements are bad
function sgp4(t,    xmdf, argpdf, nodedf, argpm, mm, t2, nodem, tempa, tempe, templ, delomg, q, delm,
		temp, t3, t4, nm, em, am, xlm, sinim, cosim, axnl, aynl, xl, u, eo1, tem5, ktr, sineo1,
		coseo1, ecose, esine, el2, pl, rl, betal, sinu, cosu, su, sin2u, cos2u, temp1, temp2,
		mrt, xnode, xinc, sinsu, cossu, snod, cnod, sini, cosi, xmx, xmy) {
	xmdf = MO + MDOT * t
	argpdf = ARGPO + ARGPDOT * t
	nodedf = NODEO + NODEDOT * t
	argpm = argpdf
	mm = xmdf
	t2 = t * t
	nodem = nodedf + NODECF * t2
	tempa = 1.0 - CC1 * t
	tempe = BSTAR * CC4 * t
	templ = T2COF * t2
	if (ISIMP != 1) {
		delomg = OMGCOF * t
		q = 1.0 + ETA * cos(xmdf)
		delm = XMCOF * (q * q * q - DELMO)
		temp = delomg + delm
		mm = xmdf + temp
		argpm = argpdf - temp
		t3 = t2 * t
		t4 = t3 * t
		tempa = tempa - D2 * t2 - D3 * t3 - D4 * t4
		tempe = tempe + BSTAR * CC5 * (sin(mm) - SINMAO)
		templ = templ + T3COF * t3 + t4 * (T4COF + t * T5COF)
	}
	nm = NO
	em = ECCO
	if (nm <= 0.0) return 2
	am = ((XKE / nm) ^ X2O3) * tempa * tempa
	nm = XKE / (am ^ 1.5)
	em = em - tempe
	if (em >= 1.0 || em < -0.001) return 1
	if (em < 1.0e-6) em = 1.0e-6
	mm = mm + NO * templ
	xlm = mm + argpm + nodem
	nodem = mod2pi(nodem)
	argpm = mod2pi(argpm)
	xlm = mod2pi(xlm)
	mm = mod2pi(xlm - argpm - nodem)
	sinim = sin(INCLO)
	cosim = cos(INCLO)

	# long period periodics
	axnl = em * cos(argpm)
	temp = 1.0 / (am * (1.0 - em * em))
	aynl = em * sin(argpm) + temp * AYCOF
	xl = mm + argpm + nodem + temp * XLCOF * axnl

	# solve Kepler's equation
	u = mod2pi(xl - nodem)
	eo1 = u
	tem5 = 9999.9
	ktr = 1
	while (abs(tem5) >= 1.0e-12 && ktr <= 10) {
		sineo1 = sin(eo1)
		coseo1 = cos(eo1)
		tem5 = 1.0 - coseo1 * axnl - sineo1 * aynl
		tem5 = (u - aynl * coseo1 + axnl * sineo1 - eo1) / tem5
		if (abs(tem5) >= 0.95) tem5 = tem5 > 0.0 ? 0.95 : -0.95
		eo1 = eo1 + tem5
		ktr = ktr + 1
	}

	# short period preliminary quantities
	ecose = axnl * coseo1 + aynl * sineo1
	esine = axnl * sineo1 - aynl * coseo1
	el2 = axnl * axnl + aynl * aynl
	pl = am * (1.0 - el2)
	if (pl < 0.0) return 4
	rl = am * (1.0 - ecose)
	betal = sqrt(1.0 - el2)
	temp = esine / (1.0 + betal)
	sinu = am / rl * (sineo1 - aynl - axnl * temp)
	cosu = am / rl * (coseo1 - axnl + aynl * temp)
	su = atan2(sinu, cosu)
	sin2u = (cosu + cosu) * sinu
	cos2u = 1.0 - 2.0 * sinu * sinu
	temp = 1.0 / pl
	temp1 = 0.5 * J2 * temp
	temp2 = temp1 * temp

	# short period periodics
	mrt = rl * (1.0 - 1.5 * temp2 * betal * CON41) + 0.5 * temp1 * X1MTH2 * cos2u
	su = su - 0.25 * temp2 * X7THM1 * sin2u
	xnode = nodem + 1.5 * temp2 * cosim * sin2u
	xinc = INCLO + 1.5 * temp2 * cosim * sinim * cos2u
	if (mrt < 1.0) return 6

	# orientation vectors
	sinsu = sin(su)
	cossu = cos(su)
	snod = sin(xnode)
	cnod = cos(xnode)
	sini = sin(xinc)
	cosi = cos(xinc)
	xmx = -snod * cosi
	xmy = cnod * cosi
	RX = mrt * (xmx * sinsu + cnod * cossu) * RE
	RY = mrt * (xmy * sinsu + snod * cossu) * RE
	RZ = mrt * (sini * sinsu) * RE
	return 0
}

# Greenwich mean sidereal time (radians) for a unix timestamp
function gmst(t,    jd, tut1, s) {
	jd = t / 86400.0 + 2440587.5
	tut1 = (jd - 2451545.0) / 36525.0
	s = -6.2e-6 * tut1 * tut1 * tut1 + 0.093104 * tut1 * tut1 + (876600.0 * 3600.0 + 8640184.812866) * tut1 + 67310.54841
	return mod2pi(s * DEG / 240.0)
}

# unit vector to the sun, equatorial frame (Astronomical Almanac low-precision formula)
function sun(t,    n, L, g, lam, eps) {
	n = t / 86400.0 + 2440587.5 - 2451545.0
	L = 280.460 + 0.9856474 * n
	g = (357.528 + 0.9856003 * n) * DEG
	lam = (L + 1.915 * sin(g) + 0.020 * sin(2 * g)) * DEG
	eps = (23.439 - 0.0000004 * n) * DEG
	SX = cos(lam)
	SY = cos(eps) * sin(lam)
	SZ = sin(eps) * sin(lam)
}

function set_observer(lat, lon, alt_m,    e2, n, h) {
	OLAT = lat * DEG
	OLON = lon * DEG
	h = alt_m / 1000.0
	e2 = WGS84_F * (2.0 - WGS84_F)
	n = WGS84_A / sqrt(1.0 - e2 * sin(OLAT) * sin(OLAT))
	OX = (n + h) * cos(OLAT) * cos(OLON)
	OY = (n + h) * cos(OLAT) * sin(OLON)
	OZ = (n * (1.0 - e2) + h) * sin(OLAT)
	UX = cos(OLAT) * cos(OLON)
	UY = cos(OLAT) * sin(OLON)
	UZ = sin(OLAT)
}

# where is the satellite at unix time t, seen from the observer?
# sets L_EL L_AZ (degrees), L_RNG (km), EX EY EZ (earth-fixed km); with wantsun also
# L_SUNLIT (1/0) and L_SUNALT (sun's elevation at the observer, degrees)
function look(t, wantsun,    g, cg, sg, dx, dy, dz, e, n, up, sxe, sye, proj, perp2) {
	L_ERR = sgp4((t - EPOCH) / 60.0)
	if (L_ERR) { L_EL = -90; return }
	g = gmst(t)
	cg = cos(g)
	sg = sin(g)
	EX = cg * RX + sg * RY
	EY = -sg * RX + cg * RY
	EZ = RZ
	dx = EX - OX
	dy = EY - OY
	dz = EZ - OZ
	e = -sin(OLON) * dx + cos(OLON) * dy
	n = -sin(OLAT) * cos(OLON) * dx - sin(OLAT) * sin(OLON) * dy + cos(OLAT) * dz
	up = UX * dx + UY * dy + UZ * dz
	L_RNG = sqrt(dx * dx + dy * dy + dz * dz)
	L_EL = asin(up / L_RNG) / DEG
	L_AZ = atan2(e, n) / DEG
	if (L_AZ < 0) L_AZ += 360
	if (wantsun) {
		sun(t)
		sxe = cg * SX + sg * SY
		sye = -sg * SX + cg * SY
		L_SUNALT = asin(UX * sxe + UY * sye + UZ * SZ) / DEG
		# cylindrical earth shadow: lit when on the sun side, or outside the cylinder
		proj = RX * SX + RY * SY + RZ * SZ
		perp2 = RX * RX + RY * RY + RZ * RZ - proj * proj
		L_SUNLIT = (proj > 0 || perp2 > WGS84_A * WGS84_A) ? 1 : 0
	}
}

# time between a and b at which the elevation crosses minel (the signs differ at a and b)
function crossing(a, b, rising,    m, i) {
	for (i = 0; i < 24 && b - a > 0.01; i++) {
		m = (a + b) / 2
		look(m, 0)
		if ((L_EL >= minel) == (rising ? 1 : 0)) b = m
		else a = m
	}
	return (a + b) / 2
}

function emit_pass(aos, los,    i, t, vis, azaos, azlos, tmax, elmax, azmax, n) {
	peak(aos, los)
	tmax = PK_T
	elmax = PK_EL
	azmax = L_AZ
	look(aos, 0)
	azaos = L_AZ
	look(los, 0)
	azlos = L_AZ
	vis = 0
	n = 12
	for (i = 0; i <= n; i++) {
		t = aos + (los - aos) * i / n
		look(t, 1)
		if (L_SUNLIT && L_SUNALT <= sunmax) vis = 1
	}
	printf "PASS %.0f %.0f %.0f %.1f %.0f %.0f %.0f %d\n", aos, tmax, los, elmax, azaos, azmax, azlos, vis
}

# highest elevation between a and b (single maximum assumed); sets PK_T and PK_EL
function peak(a, b,    i, m1, m2, e1) {
	for (i = 0; i < 40 && b - a > 1; i++) {
		m1 = a + (b - a) / 3
		m2 = b - (b - a) / 3
		look(m1, 0)
		e1 = L_EL
		look(m2, 0)
		if (e1 < L_EL) a = m1
		else b = m2
	}
	PK_T = (a + b) / 2
	look(PK_T, 0)
	PK_EL = L_EL
}

function find_passes(    t, tend, step, prev, prev2, cur, inpass, aos, tn) {
	step = 60
	tend = t0 + hours * 3600
	t = t0
	look(t, 0)
	if (L_ERR) { print "ERR propagation failed (code " L_ERR "): the TLE is too old or the orbit has decayed"; exit 3 }
	prev = L_EL
	prev2 = prev
	inpass = (prev >= minel)
	if (inpass) aos = t0
	while (t < tend || inpass) {
		tn = t + step
		look(tn, 0)
		cur = L_EL
		if (!inpass && cur >= minel) {
			aos = crossing(t, tn, 1)
			inpass = 1
		} else if (inpass && cur < minel) {
			emit_pass(aos, crossing(t, tn, 0))
			inpass = 0
		} else if (!inpass && prev > prev2 && prev > cur && prev > minel - 5 && t > t0) {
			# a grazing pass can rise above minel and drop back between two samples
			peak(t - step, tn)
			if (PK_EL >= minel) emit_pass(crossing(t - step, PK_T, 1), crossing(PK_T, tn, 0))
		}
		t = tn
		prev2 = prev
		prev = cur
		if (t > tend + 3600) break
	}
}

function show_now(    lon, lat, r, e2, n, i, h) {
	look(t0, 1)
	if (L_ERR) { print "ERR propagation failed (code " L_ERR ")"; exit 3 }
	# ground point below the satellite (geodetic latitude by fixed-point iteration)
	lon = atan2(EY, EX) / DEG
	r = sqrt(EX * EX + EY * EY)
	e2 = WGS84_F * (2.0 - WGS84_F)
	lat = atan2(EZ, r * (1.0 - e2))
	for (i = 0; i < 5; i++) {
		n = WGS84_A / sqrt(1.0 - e2 * sin(lat) * sin(lat))
		h = r / cos(lat) - n
		lat = atan2(EZ, r * (1.0 - e2 * n / (n + h)))
	}
	printf "NOW %.1f %.0f %.0f %.2f %.2f %.0f %d %.1f\n", L_EL, L_AZ, L_RNG, lat / DEG, lon, h, L_SUNLIT, L_SUNALT
}

BEGIN {
	PI = atan2(0, -1)
	TWOPI = 2 * PI
	DEG = PI / 180
	X2O3 = 2.0 / 3.0
	# WGS-72 constants, as the TLE format assumes
	RE = 6378.135
	XKE = 60.0 / sqrt(RE * RE * RE / 398600.8)
	J2 = 0.001082616
	J3OJ2 = -0.00000253881 / J2
	J4 = -0.00000165597
	# WGS-84 ellipsoid for the observer
	WGS84_A = 6378.137
	WGS84_F = 1.0 / 298.257223563
	if (hours == "") hours = 48
	if (minel == "") minel = 10
	if (sunmax == "") sunmax = -6
	if (alt_m == "") alt_m = 0
}

{ sub(/\r$/, "") }
/^1 / && L1 == "" { L1 = $0 }
/^2 / && L2 == "" { L2 = $0 }

END {
	if (L1 == "" || L2 == "") { print "BAD no two-line element set found"; exit 2 }
	why = parse_tle(L1, L2)
	if (why != "") { print "BAD " why; exit 2 }
	if (mode == "check") { printf "OK %.0f %d\n", EPOCH, CATNR; exit 0 }
	sgp4init()
	if (mode == "teme") {
		n = split(tlist, T, ",")
		for (i = 1; i <= n; i++) {
			err = sgp4(T[i] + 0)
			if (err) printf "TEME %s ERR %d\n", T[i], err
			else printf "TEME %s %.6f %.6f %.6f\n", T[i], RX, RY, RZ
		}
		exit 0
	}
	set_observer(lat + 0, lon + 0, alt_m + 0)
	t0 = t0 + 0
	if (mode == "passes") find_passes()
	else if (mode == "now") show_now()
	else { print "BAD unknown mode"; exit 2 }
}
