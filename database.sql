-- =========================================
-- HEALTH-AI DATABASE
-- PostgreSQL / SUPABASE
-- =========================================

CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- =========================================
-- 1. PROFILES TABLE
-- =========================================

CREATE TABLE IF NOT EXISTS public.profiles (
    id UUID PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
    full_name TEXT NOT NULL DEFAULT '',
    email TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'patient'
        CHECK (role IN ('patient', 'doctor', 'admin')),
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- =========================================
-- 2. DOCTOR PROFILES TABLE
-- =========================================

CREATE TABLE IF NOT EXISTS public.doctor_profiles (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),

    user_id UUID UNIQUE NOT NULL
        REFERENCES public.profiles(id) ON DELETE CASCADE,

    specialization TEXT NOT NULL,
    qualification TEXT,
    experience_years INTEGER DEFAULT 0,
    bio TEXT,

    status TEXT DEFAULT 'pending'
        CHECK (status IN ('pending', 'approved', 'rejected')),

    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- =========================================
-- 3. APPOINTMENTS TABLE
-- =========================================

CREATE TABLE IF NOT EXISTS public.appointments (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),

    patient_id UUID NOT NULL
        REFERENCES public.profiles(id) ON DELETE CASCADE,

    doctor_id UUID NOT NULL
        REFERENCES public.profiles(id) ON DELETE CASCADE,

    requested_date DATE NOT NULL,

    reason TEXT,

    status TEXT DEFAULT 'pending'
        CHECK (status IN ('pending', 'accepted', 'rejected')),

    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- =========================================
-- 4. AUTOMATIC PROFILE CREATION
-- =========================================

CREATE OR REPLACE FUNCTION public.handle_new_user()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
BEGIN

    INSERT INTO public.profiles (
        id,
        full_name,
        email,
        role
    )
    VALUES (
        NEW.id,
        COALESCE(NEW.raw_user_meta_data->>'full_name', ''),
        COALESCE(NEW.email, ''),
        CASE
            WHEN NEW.raw_user_meta_data->>'role' = 'doctor'
            THEN 'doctor'
            ELSE 'patient'
        END
    );

    RETURN NEW;

END;
$$;

DROP TRIGGER IF EXISTS on_auth_user_created ON auth.users;

CREATE TRIGGER on_auth_user_created
AFTER INSERT ON auth.users
FOR EACH ROW
EXECUTE FUNCTION public.handle_new_user();

-- =========================================
-- 5. ENABLE ROW LEVEL SECURITY
-- =========================================

ALTER TABLE public.profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.doctor_profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.appointments ENABLE ROW LEVEL SECURITY;

-- =========================================
-- 6. TABLE PERMISSIONS
-- =========================================

GRANT SELECT, UPDATE ON public.profiles TO authenticated;

GRANT SELECT, INSERT, UPDATE
ON public.doctor_profiles TO authenticated;

GRANT SELECT, INSERT, UPDATE
ON public.appointments TO authenticated;

-- =========================================
-- 7. PROFILE POLICIES
-- =========================================

CREATE POLICY "Read own profile or admin"
ON public.profiles
FOR SELECT
TO authenticated
USING (
    id = auth.uid()
    OR EXISTS (
        SELECT 1
        FROM public.profiles p
        WHERE p.id = auth.uid()
        AND p.role = 'admin'
    )
);

CREATE POLICY "Admin updates profiles"
ON public.profiles
FOR UPDATE
TO authenticated
USING (
    EXISTS (
        SELECT 1 FROM public.profiles p
        WHERE p.id = auth.uid()
        AND p.role = 'admin'
    )
)
WITH CHECK (
    EXISTS (
        SELECT 1 FROM public.profiles p
        WHERE p.id = auth.uid()
        AND p.role = 'admin'
    )
);

-- =========================================
-- 8. DOCTOR POLICIES
-- =========================================

CREATE POLICY "View approved doctors or own profile"
ON public.doctor_profiles
FOR SELECT
TO authenticated
USING (
    status = 'approved'
    OR user_id = auth.uid()
    OR EXISTS (
        SELECT 1 FROM public.profiles p
        WHERE p.id = auth.uid()
        AND p.role = 'admin'
    )
);

CREATE POLICY "Doctor creates own profile"
ON public.doctor_profiles
FOR INSERT
TO authenticated
WITH CHECK (
    user_id = auth.uid()
    AND EXISTS (
        SELECT 1 FROM public.profiles p
        WHERE p.id = auth.uid()
        AND p.role = 'doctor'
    )
);

CREATE POLICY "Doctor or admin updates profile"
ON public.doctor_profiles
FOR UPDATE
TO authenticated
USING (
    user_id = auth.uid()
    OR EXISTS (
        SELECT 1 FROM public.profiles p
        WHERE p.id = auth.uid()
        AND p.role = 'admin'
    )
)
WITH CHECK (
    user_id = auth.uid()
    OR EXISTS (
        SELECT 1 FROM public.profiles p
        WHERE p.id = auth.uid()
        AND p.role = 'admin'
    )
);

-- =========================================
-- 9. APPOINTMENT POLICIES
-- =========================================

CREATE POLICY "Participants view appointments"
ON public.appointments
FOR SELECT
TO authenticated
USING (
    patient_id = auth.uid()
    OR doctor_id = auth.uid()
    OR EXISTS (
        SELECT 1 FROM public.profiles p
        WHERE p.id = auth.uid()
        AND p.role = 'admin'
    )
);

CREATE POLICY "Patient creates appointment"
ON public.appointments
FOR INSERT
TO authenticated
WITH CHECK (
    patient_id = auth.uid()
    AND EXISTS (
        SELECT 1 FROM public.profiles p
        WHERE p.id = auth.uid()
        AND p.role = 'patient'
    )
    AND EXISTS (
        SELECT 1 FROM public.doctor_profiles d
        WHERE d.user_id = doctor_id
        AND d.status = 'approved'
    )
);

CREATE POLICY "Doctor updates own appointments"
ON public.appointments
FOR UPDATE
TO authenticated
USING (
    doctor_id = auth.uid()
)
WITH CHECK (
    doctor_id = auth.uid()
    AND status IN ('accepted', 'rejected', 'pending')
);

-- =========================================
-- DATABASE CREATED
-- =========================================