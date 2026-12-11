#include "FootballBallSim.h"

namespace
{
	const FVector Up(0, 0, 1);
	const FVector Zero(0, 0, 0);

	FORCEINLINE double Dot(const FVector& A, const FVector& B) { return FVector::DotProduct(A, B); }
	FORCEINLINE FVector Cross(const FVector& A, const FVector& B) { return FVector::CrossProduct(A, B); }
	FORCEINLINE FVector Norm(const FVector& A)
	{
		const double L = A.Size();
		return L < 1e-9 ? Zero : A / L;
	}
	FORCEINLINE double Smoothstep(double E0, double E1, double X)
	{
		const double T = FMath::Clamp((X - E0) / (E1 - E0), 0.0, 1.0);
		return T * T * (3.0 - 2.0 * T);
	}
	FVector ClosestOnSegment(const FVector& A, const FVector& B, const FVector& P, double& OutT)
	{
		const FVector AB = B - A;
		const double D = Dot(AB, AB);
		OutT = D < 1e-12 ? 0.0 : FMath::Clamp(Dot(P - A, AB) / D, 0.0, 1.0);
		return A + AB * OutT;
	}
}

FFBMaterial FBPartMaterial(EFBPart Part)
{
	switch (Part)
	{
	case EFBPart::Foot: return { 0.60, 0.50 };
	case EFBPart::Leg:  return { 0.45, 0.40 };
	case EFBPart::Body: return { 0.30, 0.40 };
	case EFBPart::Head: return { 0.55, 0.40 };
	case EFBPart::Arm:  return { 0.35, 0.40 };
	case EFBPart::Post: return { 0.75, 0.20 };
	case EFBPart::Net:  return { 0.05, 0.80 };
	case EFBPart::Wall: return { 0.60, 0.30 };
	default:            return { 0.60, 0.55 };
	}
}

double FFootballBallSim::DragCoefficient(double Speed) const
{
	const FFBParams& P = Params;
	return P.CdLow + (P.CdHigh - P.CdLow) * Smoothstep(P.CrisisV0, P.CrisisV1, Speed);
}

FVector FFootballBallSim::AirAccel(const FVector& V, const FVector& W) const
{
	const FFBParams& P = Params;
	const double Speed = V.Size();
	if (Speed < 1e-6) return Zero;
	const double Q = 0.5 * P.AirDensity * P.Area() * Speed * Speed;
	FVector A = Zero;
	if (bDrag) A = V * (-Q * DragCoefficient(Speed) / (Speed * P.Mass));
	const double WMag = W.Size();
	if (bMagnus && WMag > 1e-6)
	{
		const double S = P.Radius * WMag / Speed;
		const double Cl = FMath::Min(P.MagnusK * S, P.MagnusClMax);
		A += Norm(Cross(W, V)) * (Q * Cl / P.Mass);
	}
	return A;
}

double FFootballBallSim::ResolveContact(FVector& V, FVector& W, const FVector& N, const FVector& SurfV,
	const FFBMaterial& Mat, const FFBParams& P, double OtherInvMass)
{
	const FVector R = N * -P.Radius;                 // centre -> contact point
	const FVector Rel = V + Cross(W, R) - SurfV;
	const double Vn = Dot(Rel, N);
	if (Vn >= 0.0) return 0.0;
	const double InvM = 1.0 / P.Mass;
	const double Jn = -(1.0 + Mat.Restitution) * Vn / (InvM + OtherInvMass);
	V += N * (Jn * InvM);
	const FVector RelT = Rel - N * Vn;
	const double Slip = RelT.Size();
	if (Slip > 1e-6)
	{
		const double Kt = InvM + P.Radius * P.Radius / P.Inertia() + OtherInvMass;
		const double Jt = FMath::Min(Mat.Friction * Jn, Slip / Kt);
		const FVector J = RelT * (-Jt / Slip);
		V += J * InvM;
		W += Cross(R, J) / P.Inertia();
	}
	return Jn;
}

double FFootballBallSim::ResolveSurface(const FVector& N, const FVector& SurfaceVel, const FFBMaterial& Mat, double OtherInvMass)
{
	State.bGrounded = false;
	State.bAsleep = false;
	return ResolveContact(State.V, State.W, N, SurfaceVel, Mat, Params, OtherInvMass);
}

void FFootballBallSim::Kick(const FVector& Velocity, const FVector& Spin)
{
	State.V = Velocity;
	State.W = Spin;
	State.bGrounded = false;
	State.bAsleep = false;
}

FFBContact FFootballBallSim::KickWithFoot(const FVector& FootVel, const FVector& HitOffset, double FootMass)
{
	const FVector N = Norm(HitOffset * -1.0);
	const double VIn = State.V.Size();
	const double Jn = ResolveContact(State.V, State.W, N, FootVel, FBPartMaterial(EFBPart::Foot), Params, 1.0 / FootMass);
	State.bGrounded = false;
	State.bAsleep = false;
	FFBContact C;
	C.Time = Time; C.Part = EFBPart::Foot; C.Owner = -1; C.Point = State.P + HitOffset;
	C.Normal = N; C.Impulse = Jn; C.SpeedIn = VIn; C.SpeedOut = State.V.Size();
	Contacts.Add(C);
	return C;
}

bool FFootballBallSim::CapsuleNear(const TArray<FFBCapsule>& Caps) const
{
	for (int32 i = 0; i < Caps.Num(); ++i)
	{
		double T;
		const FVector Q = ClosestOnSegment(Caps[i].A, Caps[i].B, State.P, T);
		if ((State.P - Q).Size() < Caps[i].Radius + Params.Radius + 0.05) return true;
	}
	return false;
}

double& FFootballBallSim::CooldownFor(int32 Owner, EFBPart Part)
{
	for (int32 i = 0; i < Cooldowns.Num(); ++i)
		if (Cooldowns[i].Owner == Owner && Cooldowns[i].Part == Part) return Cooldowns[i].Time;
	Cooldowns.Add({ Owner, Part, -1.0 });
	return Cooldowns[Cooldowns.Num() - 1].Time;
}

void FFootballBallSim::Step(double Dt, const TArray<FFBCapsule>& Capsules)
{
	if (State.bAsleep && !CapsuleNear(Capsules))
	{
		Time += Dt;
		return;
	}
	double MaxCapSpeed = 0.0;
	for (int32 i = 0; i < Capsules.Num(); ++i)
		MaxCapSpeed = FMath::Max(MaxCapSpeed, FMath::Max(Capsules[i].VA.Size(), Capsules[i].VB.Size()));
	const double Travel = (State.V.Size() + MaxCapSpeed) * Dt;
	const int32 N = FMath::Clamp((int32)FMath::CeilToInt(Travel / Params.MaxTravel), 1, Params.MaxSubsteps);
	const double H = Dt / N;
	TArray<FFBCapsule> Caps;
	for (int32 i = 0; i < N; ++i)
	{
		// capsules are given at the end-of-frame pose; rewind along their velocity
		const double K = H * (i + 1) - Dt;
		Caps.Reset();
		for (int32 c = 0; c < Capsules.Num(); ++c)
		{
			FFBCapsule Cap = Capsules[c];
			Cap.A += Cap.VA * K;
			Cap.B += Cap.VB * K;
			Caps.Add(Cap);
		}
		Substep(H, Caps);
	}
}

void FFootballBallSim::Substep(double H, const TArray<FFBCapsule>& Caps)
{
	const FFBParams& P = Params;
	FVector Pos = State.P, V = State.V, W = State.W;
	const double RestZ = GroundZ + P.Radius;
	bool bOnGround = State.bGrounded && Pos.Z <= RestZ + 1e-4;

	// integrate (semi-implicit Euler)
	FVector A = AirAccel(V, W) + FVector(0, 0, -P.Gravity);
	if (bOnGround) A.Z = 0.0;
	V += A * H;
	if (!bOnGround) W *= FMath::Exp(-H / P.SpinTauAir);
	else Rolling(V, W, H);
	Pos += V * H;

	// ground
	if (Pos.Z < RestZ)
	{
		Pos.Z = RestZ;
		const double Impact = -V.Z;
		if (Impact > P.BounceMinV)
		{
			FFBMaterial M;
			M.Restitution = P.GroundELow + (P.GroundEHigh - P.GroundELow) * FMath::Clamp(Impact / P.GroundEV, 0.0, 1.0);
			M.Friction = P.GroundImpactMu;
			const double VIn = V.Size();
			const double Jn = ResolveContact(V, W, Up, Zero, M, P);
			FFBContact C;
			C.Time = Time; C.Part = EFBPart::Ground; C.Point = FVector(Pos.X, Pos.Y, GroundZ);
			C.Normal = Up; C.Impulse = Jn; C.SpeedIn = VIn; C.SpeedOut = V.Size();
			Contacts.Add(C);
			bOnGround = false;
		}
		else
		{
			V.Z = 0.0;
			bOnGround = true;
		}
	}
	else if (Pos.Z > RestZ + 1e-3)
	{
		bOnGround = false;
	}

	// players
	for (int32 i = 0; i < Caps.Num(); ++i)
	{
		const FFBCapsule& Cap = Caps[i];
		double T;
		const FVector Q = ClosestOnSegment(Cap.A, Cap.B, Pos, T);
		const FVector D = Pos - Q;
		const double Dist = D.Size();
		const double MinD = Cap.Radius + P.Radius;
		if (Dist >= MinD) continue;
		const FVector SurfV = Cap.VA + (Cap.VB - Cap.VA) * T;
		FVector Nrm = Dist > 1e-6 ? D / Dist : Norm(V - SurfV);
		if (Nrm.IsNearlyZero()) Nrm = Up;
		Pos = Q + Nrm * MinD;                                    // depenetrate
		const double VIn = V.Size();
		const double Jn = ResolveContact(V, W, Nrm, SurfV, FBPartMaterial(Cap.Part), P, Cap.InvMass);
		if (Jn > 0.0)
		{
			double& Last = CooldownFor(Cap.Owner, Cap.Part);
			if (Time - Last > 0.1)                               // one logged touch per part per 0.1 s
			{
				FFBContact C;
				C.Time = Time; C.Part = Cap.Part; C.Owner = Cap.Owner; C.Point = Pos - Nrm * P.Radius;
				C.Normal = Nrm; C.Impulse = Jn; C.SpeedIn = VIn; C.SpeedOut = V.Size();
				Contacts.Add(C);
			}
			Last = Time;
			bOnGround = bOnGround && Pos.Z <= RestZ + 1e-4;
		}
	}

	const bool bSleep = bOnGround && V.Size() < P.SleepV && Caps.Num() == 0;
	if (bSleep) { V = Zero; W = Zero; }
	State.P = Pos; State.V = V; State.W = W;
	State.bGrounded = bOnGround; State.bAsleep = bSleep;
	Time += H;
}

void FFootballBallSim::Rolling(FVector& V, FVector& W, double H) const
{
	const FFBParams& P = Params;
	const FVector R = Up * -P.Radius;
	FVector Slip = V + Cross(W, R);
	Slip.Z = 0.0;
	const double Sl = Slip.Size();
	const double Kt = 1.0 / P.Mass + P.Radius * P.Radius / P.Inertia();
	if (Sl > 1e-3)
	{
		const double Jt = FMath::Min(P.GroundMu * P.Mass * P.Gravity * H, Sl / Kt);
		const FVector J = Slip * (-Jt / Sl);
		V += J / P.Mass;
		W += Cross(R, J) / P.Inertia();
	}
	else
	{
		const double Wz = W.Z;
		W = Cross(Up, V) / P.Radius;
		W.Z += Wz;
	}
	const double Sp = FMath::Sqrt(V.X * V.X + V.Y * V.Y);
	if (Sp > 1e-6)
	{
		const double Dec = (P.RollingMu * P.Gravity + P.RollingLin * Sp) * H;
		const double F = FMath::Max(Sp - Dec, 0.0) / Sp;
		V.X *= F; V.Y *= F;
		if (Sl <= 1e-3) { W.X *= F; W.Y *= F; }
	}
	W.Z *= FMath::Exp(-H / P.SpinZTauGround);
}

void FFootballBallSim::Predict(double Seconds, double Dt, TArray<FVector>& OutPoints) const
{
	FFootballBallSim Ghost;
	Ghost.Params = Params; Ghost.State = State; Ghost.Time = Time; Ghost.GroundZ = GroundZ;
	Ghost.bDrag = bDrag; Ghost.bMagnus = bMagnus;
	const TArray<FFBCapsule> None;
	OutPoints.Reset();
	OutPoints.Add(Ghost.State.P);
	for (double T = 0.0; T < Seconds && !Ghost.State.bAsleep; T += Dt)
	{
		Ghost.Step(Dt, None);
		OutPoints.Add(Ghost.State.P);
	}
}
